from __future__ import annotations

import os

from dotenv import load_dotenv


load_dotenv()
from dataclasses import dataclass


def _get_env(name: str, default: str | None = None) -> str | None:
    value = os.getenv(name)
    if value is None or value.strip() == "":
        return default
    return value


@dataclass(frozen=True)
class Settings:
    factset_api_key: str | None
    factset_username: str | None
    factset_password: str | None
    massive_api_key: str | None
    bluesky_handle: str | None
    bluesky_app_password: str | None
    bluesky_ws_url: str
    sample_mode: bool
    sample_path: str
    db_path: str
    ingestion_poll_seconds: int
    event_lookback_hours: int


SETTINGS = Settings(
    factset_api_key=_get_env("FACTSET_API_KEY"),
    factset_username=_get_env("FACTSET_USERNAME"),
    factset_password=_get_env("FACTSET_PASSWORD"),
    massive_api_key=_get_env("MASSIVE_API_KEY"),
    bluesky_handle=_get_env("BLUESKY_HANDLE"),
    bluesky_app_password=_get_env("BLUESKY_APP_PASSWORD"),
    bluesky_ws_url=_get_env(
        "BLUESKY_WS_URL", "wss://bsky.network/xrpc/com.atproto.sync.subscribeRepos"
    )
    or "wss://bsky.network/xrpc/com.atproto.sync.subscribeRepos",
    sample_mode=_get_env("SAMPLE_MODE", "false").lower() == "true",
    sample_path=_get_env("SAMPLE_PATH", "sample_posts.jsonl")
    or "sample_posts.jsonl",
    db_path=_get_env("DB_PATH", "tradealert.db") or "tradealert.db",
    ingestion_poll_seconds=int(_get_env("INGESTION_POLL_SECONDS", "15") or "15"),
    event_lookback_hours=int(_get_env("EVENT_LOOKBACK_HOURS", "6") or "6"),
)
