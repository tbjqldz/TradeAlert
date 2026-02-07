from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import pandas as pd
import requests

from config import SETTINGS


logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Reaction:
    symbol: str
    r1: float | None
    r5: float | None
    r15: float | None
    vol_ratio_5: float | None
    fetched_at: str


class MassiveClient:
    def __init__(self, api_key: str | None) -> None:
        self.api_key = api_key
        self.base_url = "https://api.polygon.io"
        self.last_call = 0.0

    def _throttle(self, min_interval: float = 0.2) -> None:
        elapsed = time.time() - self.last_call
        if elapsed < min_interval:
            time.sleep(min_interval - elapsed)
        self.last_call = time.time()

    def get_aggregates(
        self, symbol: str, start: datetime, end: datetime, multiplier: int = 1
    ) -> list[dict[str, Any]]:
        if not self.api_key:
            return []
        self._throttle()
        url = (
            f"{self.base_url}/v2/aggs/ticker/{symbol}/range/{multiplier}/minute/"
            f"{start.date()}/{end.date()}"
        )
        params = {
            "adjusted": "true",
            "sort": "asc",
            "limit": 50000,
            "apiKey": self.api_key,
        }
        try:
            response = requests.get(url, params=params, timeout=10)
            response.raise_for_status()
            payload = response.json()
            return payload.get("results", [])
        except requests.RequestException as exc:
            logger.warning("Massive aggregates failed for %s: %s", symbol, exc)
            return []


def _compute_returns(df: pd.DataFrame, event_time: datetime) -> tuple[float | None, float | None, float | None]:
    if df.empty:
        return None, None, None
    df = df.copy()
    df["timestamp"] = pd.to_datetime(df["t"], unit="ms", utc=True)
    df = df.sort_values("timestamp")
    event_idx = df["timestamp"].searchsorted(pd.Timestamp(event_time, tz=timezone.utc))
    if event_idx >= len(df):
        return None, None, None
    base_price = df.iloc[event_idx]["c"]

    def _return_at(minutes: int) -> float | None:
        target_idx = event_idx + minutes
        if target_idx >= len(df):
            return None
        target_price = df.iloc[target_idx]["c"]
        return (target_price - base_price) / base_price if base_price else None

    return _return_at(1), _return_at(5), _return_at(15)


def _volume_ratio(df: pd.DataFrame, event_time: datetime) -> float | None:
    if df.empty:
        return None
    df = df.copy()
    df["timestamp"] = pd.to_datetime(df["t"], unit="ms", utc=True)
    df = df.sort_values("timestamp")
    event_idx = df["timestamp"].searchsorted(pd.Timestamp(event_time, tz=timezone.utc))
    if event_idx >= len(df):
        return None
    window = df.iloc[event_idx : event_idx + 5]
    if window.empty:
        return None
    vol_5 = window["v"].sum()
    baseline = df.iloc[max(0, event_idx - 50) : event_idx]
    if baseline.empty:
        return None
    baseline_5 = baseline.groupby(baseline.index // 5)["v"].sum().mean()
    if baseline_5 and baseline_5 > 0:
        return float(vol_5 / baseline_5)
    return None


def fetch_reaction(symbol: str, event_time: datetime, client: MassiveClient) -> Reaction:
    start = event_time - timedelta(minutes=10)
    end = event_time + timedelta(minutes=30)
    data = client.get_aggregates(symbol, start, end)
    df = pd.DataFrame(data)
    r1, r5, r15 = _compute_returns(df, event_time)
    vol_ratio = _volume_ratio(df, event_time)
    return Reaction(
        symbol=symbol,
        r1=r1,
        r5=r5,
        r15=r15,
        vol_ratio_5=vol_ratio,
        fetched_at=datetime.utcnow().isoformat(),
    )
