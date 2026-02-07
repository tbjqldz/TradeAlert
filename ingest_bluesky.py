from __future__ import annotations

import asyncio
import json
import logging
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

import websockets

from config import SETTINGS
from nlp import is_allowed_content


logger = logging.getLogger(__name__)

BLACKLIST_PATTERNS = ["free money", "airdrop", "giveaway", "dm me", "whatsapp"]
REPEATED_CHAR_REGEX = re.compile(r"(.)\1{5,}")
LINK_REGEX = re.compile(r"https?://")
CASHTAG_REGEX = re.compile(r"\$[A-Z]{1,5}")


@dataclass(frozen=True)
class Post:
    post_id: str
    author_handle: str
    created_at: str
    text: str
    raw_json: dict[str, Any]


def is_spammy(text: str) -> bool:
    text_lower = text.lower()
    if any(pattern in text_lower for pattern in BLACKLIST_PATTERNS):
        return True
    if len(CASHTAG_REGEX.findall(text)) > 6:
        return True
    if len(LINK_REGEX.findall(text)) > 2:
        return True
    if REPEATED_CHAR_REGEX.search(text):
        return True
    return False


def should_keep(text: str) -> bool:
    if is_spammy(text):
        return False
    return is_allowed_content(text)


def _parse_record(payload: dict[str, Any]) -> Post | None:
    record = payload.get("record") or payload.get("commit", {}).get("record")
    if not record:
        return None
    if record.get("$type") not in {"app.bsky.feed.post"}:
        return None
    text = record.get("text", "")
    if not text:
        return None
    if not should_keep(text):
        return None
    post_id = payload.get("uri") or payload.get("commit", {}).get("repo", "")
    author = payload.get("author") or payload.get("repo") or payload.get("did", "unknown")
    created_at = record.get("createdAt") or datetime.utcnow().isoformat()
    return Post(post_id=post_id, author_handle=author, created_at=created_at, text=text, raw_json=payload)


async def stream_bluesky(callback: Callable[[Post], None]) -> None:
    logger.info("Connecting to Bluesky stream: %s", SETTINGS.bluesky_ws_url)
    async with websockets.connect(SETTINGS.bluesky_ws_url, ping_interval=20, ping_timeout=20) as ws:
        async for message in ws:
            try:
                payload = json.loads(message)
            except json.JSONDecodeError:
                continue
            post = _parse_record(payload)
            if post:
                callback(post)


def replay_sample(callback: Callable[[Post], None]) -> None:
    sample_path = Path(SETTINGS.sample_path)
    if not sample_path.exists():
        logger.warning("Sample path not found: %s", sample_path)
        return
    with sample_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            payload = json.loads(line)
            post = _parse_record(payload)
            if post:
                callback(post)


def run_ingestion(callback: Callable[[Post], None]) -> None:
    if SETTINGS.sample_mode:
        logger.info("Running in sample replay mode")
        replay_sample(callback)
        return
    try:
        asyncio.run(stream_bluesky(callback))
    except KeyboardInterrupt:
        logger.info("Ingestion stopped")
