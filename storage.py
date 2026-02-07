from __future__ import annotations

import json
import logging
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable


logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class EventRecord:
    id: int
    created_at: str
    event_time: str
    event_type: str
    confidence: float
    primary_symbol: str
    primary_name: str
    raw_text: str
    score: float


class Storage:
    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        cursor = self._conn.cursor()
        cursor.executescript(
            """
            CREATE TABLE IF NOT EXISTS posts (
                id TEXT PRIMARY KEY,
                created_at TEXT,
                author TEXT,
                text TEXT,
                raw_json TEXT
            );
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT,
                event_time TEXT,
                event_type TEXT,
                confidence REAL,
                primary_symbol TEXT,
                primary_name TEXT,
                raw_text TEXT,
                score REAL
            );
            CREATE TABLE IF NOT EXISTS impacts (
                event_id INTEGER,
                symbol TEXT,
                reason TEXT,
                weight REAL,
                category TEXT
            );
            CREATE TABLE IF NOT EXISTS reactions (
                event_id INTEGER,
                symbol TEXT,
                r1 REAL,
                r5 REAL,
                r15 REAL,
                vol_ratio_5 REAL,
                fetched_at TEXT
            );
            CREATE TABLE IF NOT EXISTS mappings (
                entity TEXT PRIMARY KEY,
                canonical_json TEXT,
                updated_at TEXT
            );
            CREATE TABLE IF NOT EXISTS event_keywords (
                event_id INTEGER,
                keyword TEXT
            );
        """
        )
        self._conn.commit()

    def upsert_post(
        self, post_id: str, created_at: str, author: str, text: str, raw_json: dict[str, Any]
    ) -> None:
        cursor = self._conn.cursor()
        cursor.execute(
            """
            INSERT OR REPLACE INTO posts (id, created_at, author, text, raw_json)
            VALUES (?, ?, ?, ?, ?)
            """,
            (post_id, created_at, author, text, json.dumps(raw_json)),
        )
        self._conn.commit()

    def insert_event(
        self,
        event_time: str,
        event_type: str,
        confidence: float,
        primary_symbol: str,
        primary_name: str,
        raw_text: str,
        score: float,
        keywords: Iterable[str],
    ) -> int:
        cursor = self._conn.cursor()
        created_at = datetime.utcnow().isoformat()
        cursor.execute(
            """
            INSERT INTO events (created_at, event_time, event_type, confidence, primary_symbol,
                                primary_name, raw_text, score)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                created_at,
                event_time,
                event_type,
                confidence,
                primary_symbol,
                primary_name,
                raw_text,
                score,
            ),
        )
        event_id = cursor.lastrowid
        cursor.executemany(
            "INSERT INTO event_keywords (event_id, keyword) VALUES (?, ?)",
            [(event_id, keyword) for keyword in keywords],
        )
        self._conn.commit()
        return int(event_id)

    def insert_impacts(self, event_id: int, impacts: Iterable[dict[str, Any]]) -> None:
        cursor = self._conn.cursor()
        cursor.executemany(
            "INSERT INTO impacts (event_id, symbol, reason, weight, category) VALUES (?, ?, ?, ?, ?)",
            [
                (event_id, impact["symbol"], impact["reason"], impact["weight"], impact["category"])
                for impact in impacts
            ],
        )
        self._conn.commit()

    def insert_reactions(self, event_id: int, reactions: Iterable[dict[str, Any]]) -> None:
        cursor = self._conn.cursor()
        cursor.executemany(
            """
            INSERT INTO reactions (event_id, symbol, r1, r5, r15, vol_ratio_5, fetched_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    event_id,
                    reaction["symbol"],
                    reaction.get("r1"),
                    reaction.get("r5"),
                    reaction.get("r15"),
                    reaction.get("vol_ratio_5"),
                    reaction.get("fetched_at"),
                )
                for reaction in reactions
            ],
        )
        self._conn.commit()

    def cache_mapping(self, entity: str, canonical: dict[str, Any]) -> None:
        cursor = self._conn.cursor()
        cursor.execute(
            """
            INSERT OR REPLACE INTO mappings (entity, canonical_json, updated_at)
            VALUES (?, ?, ?)
            """,
            (entity, json.dumps(canonical), datetime.utcnow().isoformat()),
        )
        self._conn.commit()

    def get_mapping(self, entity: str) -> dict[str, Any] | None:
        cursor = self._conn.cursor()
        cursor.execute("SELECT canonical_json FROM mappings WHERE entity = ?", (entity,))
        row = cursor.fetchone()
        if not row:
            return None
        return json.loads(row["canonical_json"])

    def recent_event_texts(self, lookback_hours: int) -> list[str]:
        cursor = self._conn.cursor()
        cursor.execute(
            """
            SELECT raw_text FROM events
            WHERE event_time >= datetime('now', ?)
            ORDER BY event_time DESC
            """,
            (f"-{lookback_hours} hours",),
        )
        return [row["raw_text"] for row in cursor.fetchall()]

    def recent_keywords(self, lookback_hours: int) -> list[tuple[int, str]]:
        cursor = self._conn.cursor()
        cursor.execute(
            """
            SELECT event_id, keyword FROM event_keywords
            WHERE event_id IN (
                SELECT id FROM events WHERE event_time >= datetime('now', ?)
            )
            """,
            (f"-{lookback_hours} hours",),
        )
        return [(row["event_id"], row["keyword"]) for row in cursor.fetchall()]

    def fetch_primary_symbols(self, event_ids: Iterable[int]) -> dict[int, str]:
        ids = list(event_ids)
        if not ids:
            return {}
        placeholders = ",".join(["?"] * len(ids))
        cursor = self._conn.cursor()
        cursor.execute(
            f"SELECT id, primary_symbol FROM events WHERE id IN ({placeholders})",
            ids,
        )
        return {int(row["id"]): row["primary_symbol"] for row in cursor.fetchall()}

    def fetch_events(self, event_type: str | None, min_score: float, since_hours: int) -> list[EventRecord]:
        cursor = self._conn.cursor()
        params: list[Any] = [min_score, f"-{since_hours} hours"]
        event_filter = ""
        if event_type and event_type != "all":
            event_filter = "AND event_type = ?"
            params.insert(1, event_type)
        cursor.execute(
            f"""
            SELECT * FROM events
            WHERE score >= ?
            {event_filter}
            AND event_time >= datetime('now', ?)
            ORDER BY event_time DESC
            """,
            params,
        )
        return [EventRecord(**dict(row)) for row in cursor.fetchall()]

    def fetch_impacts(self, event_id: int) -> list[dict[str, Any]]:
        cursor = self._conn.cursor()
        cursor.execute("SELECT * FROM impacts WHERE event_id = ?", (event_id,))
        return [dict(row) for row in cursor.fetchall()]

    def fetch_reactions(self, event_id: int) -> list[dict[str, Any]]:
        cursor = self._conn.cursor()
        cursor.execute("SELECT * FROM reactions WHERE event_id = ?", (event_id,))
        return [dict(row) for row in cursor.fetchall()]

    def close(self) -> None:
        self._conn.close()
