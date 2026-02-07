from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Iterable

from storage import Storage


logger = logging.getLogger(__name__)


EVENT_KEYWORDS = {
    "ma": [
        "strategic alternatives",
        "exploring a sale",
        "in talks",
        "considering sale",
        "take-private",
        "merger",
        "acquisition",
        "acquire",
        "buyout",
    ],
    "activist": ["activist", "13d", "board seat", "proxy fight"],
    "earnings": ["guidance", "preannounce", "raises", "lowers", "earnings"],
    "regulation": ["sec", "doj", "ftc", "antitrust", "probe"],
    "distress": ["bankruptcy", "restructuring", "chapter 11", "creditors"],
    "macro": ["cpi", "pce", "fomc", "treasury auction", "boj", "ecb"],
    "crypto": ["exploit", "hack", "bridge", "etf approval", "delist"],
}

ALLOWLIST_PATTERNS = [
    "strategic alternatives",
    "exploring a sale",
    "in talks",
    "considering sale",
    "take-private",
    "activist",
    "13d",
    "board seat",
    "proxy fight",
    "guidance",
    "preannounce",
    "raises",
    "lowers",
    "sec",
    "doj",
    "ftc",
    "bankruptcy",
    "restructuring",
    "cpi",
    "pce",
    "fomc",
    "treasury auction",
    "boj",
    "ecb",
    "exploit",
    "hack",
    "bridge",
    "etf approval",
    "delist",
]

TICKER_REGEX = re.compile(r"\$[A-Z]{1,5}\b")
PAREN_TICKER_REGEX = re.compile(r"\(([A-Z]{1,5})\)")
UPPER_TOKEN_REGEX = re.compile(r"\b[A-Z]{2,5}\b")


@dataclass(frozen=True)
class EventDetection:
    event_type: str
    confidence: float
    entities: list[str]
    keywords: list[str]
    novelty: float


def _keyword_score(text: str) -> tuple[str, float, list[str]]:
    text_lower = text.lower()
    best_type = "unknown"
    best_score = 0.0
    matched_keywords: list[str] = []
    for event_type, keywords in EVENT_KEYWORDS.items():
        score = 0.0
        for keyword in keywords:
            if keyword in text_lower:
                score += 1.0
                matched_keywords.append(keyword)
        if score > best_score:
            best_score = score
            best_type = event_type
    confidence = min(1.0, best_score / 3.0) if best_score else 0.1
    return best_type, confidence, matched_keywords


def _extract_entities(text: str) -> list[str]:
    entities: set[str] = set()
    entities.update([token.strip("$") for token in TICKER_REGEX.findall(text)])
    entities.update(PAREN_TICKER_REGEX.findall(text))
    for token in UPPER_TOKEN_REGEX.findall(text):
        if token in {"SEC", "DOJ", "FTC", "CPI", "PCE", "FOMC", "BOJ", "ECB"}:
            continue
        if len(token) >= 2:
            entities.add(token)
    return sorted(entities)


def detect_event(text: str, storage: Storage, lookback_hours: int) -> EventDetection:
    event_type, confidence, keywords = _keyword_score(text)
    entities = _extract_entities(text)
    novelty = compute_novelty(text, storage, lookback_hours)
    return EventDetection(
        event_type=event_type,
        confidence=confidence,
        entities=entities,
        keywords=keywords,
        novelty=novelty,
    )


def compute_novelty(text: str, storage: Storage, lookback_hours: int) -> float:
    recent_texts = storage.recent_event_texts(lookback_hours)
    if not recent_texts:
        return 1.0
    text_lower = text.lower()
    overlaps = 0
    for recent in recent_texts:
        if text_lower[:120] in recent.lower():
            overlaps += 1
    novelty = max(0.0, 1.0 - overlaps / max(1, len(recent_texts)))
    return novelty


def is_allowed_content(text: str) -> bool:
    text_lower = text.lower()
    return any(pattern in text_lower for pattern in ALLOWLIST_PATTERNS)


def now_iso() -> str:
    return datetime.utcnow().isoformat()
