from __future__ import annotations

import logging
from collections import Counter, defaultdict
from typing import Any

from storage import Storage
from symbology import CanonicalInstrument, FactSetClient


logger = logging.getLogger(__name__)

SECTOR_ETF_MAP = {
    "technology": "XLK",
    "financials": "XLF",
    "energy": "XLE",
    "healthcare": "XLV",
    "industrials": "XLI",
    "consumer": "XLY",
    "utilities": "XLU",
    "materials": "XLB",
    "real estate": "XLRE",
    "communications": "XLC",
}

INDUSTRY_LEADERS = {
    "technology": ["AAPL", "MSFT", "GOOGL", "AMZN"],
    "financials": ["JPM", "BAC", "GS", "MS"],
    "energy": ["XOM", "CVX"],
    "healthcare": ["JNJ", "PFE", "UNH"],
    "industrials": ["GE", "HON"],
}


def _dedupe(impacts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    deduped: list[dict[str, Any]] = []
    for impact in sorted(impacts, key=lambda i: i["weight"], reverse=True):
        symbol = impact["symbol"]
        if symbol in seen:
            continue
        seen.add(symbol)
        deduped.append(impact)
    return deduped


def _peer_strategy(primary: CanonicalInstrument, factset: FactSetClient) -> list[dict[str, Any]]:
    peers = []
    if primary.factset_id:
        data = factset.factset_get_universe_peers(primary.factset_id)
        for item in data:
            symbol = item.get("symbol") or item.get("ticker")
            if symbol:
                peers.append(
                    {
                        "symbol": symbol,
                        "reason": "FactSet peers",
                        "weight": 0.8,
                        "category": "peer",
                    }
                )
    return peers


def _etf_strategy(sector: str | None) -> list[dict[str, Any]]:
    if not sector:
        return [{"symbol": "SPY", "reason": "Broad market", "weight": 0.3, "category": "etf"}]
    etf = SECTOR_ETF_MAP.get(sector.lower())
    if not etf:
        return [{"symbol": "SPY", "reason": "Broad market", "weight": 0.3, "category": "etf"}]
    return [{"symbol": etf, "reason": f"Sector ETF {sector}", "weight": 0.6, "category": "etf"}]


def _acquirer_strategy(event_type: str, sector: str | None) -> list[dict[str, Any]]:
    if event_type != "ma":
        return []
    leaders = INDUSTRY_LEADERS.get(sector or "", [])
    return [
        {"symbol": leader, "reason": "Likely acquirer", "weight": 0.5, "category": "acquirer"}
        for leader in leaders
    ]


def _keyword_cluster_strategy(storage: Storage, keywords: list[str], lookback_hours: int) -> list[dict[str, Any]]:
    if not keywords:
        return []
    recent = storage.recent_keywords(lookback_hours)
    keyword_to_events: dict[str, set[int]] = defaultdict(set)
    for event_id, keyword in recent:
        keyword_to_events[keyword].add(event_id)
    event_ids: set[int] = set()
    for keyword in keywords:
        event_ids |= keyword_to_events.get(keyword, set())
    primary_by_event = storage.fetch_primary_symbols(event_ids)
    counts = Counter(primary_by_event.values())
    impacts = [
        {
            "symbol": symbol,
            "reason": "Keyword cluster sympathy",
            "weight": min(0.4 + count * 0.1, 0.8),
            "category": "sympathy",
        }
        for symbol, count in counts.items()
    ]
    return impacts


def build_impacts(
    primary: CanonicalInstrument,
    event_type: str,
    keywords: list[str],
    sector: str | None,
    storage: Storage,
    factset: FactSetClient,
    lookback_hours: int,
) -> list[dict[str, Any]]:
    impacts: list[dict[str, Any]] = []
    impacts.extend(_peer_strategy(primary, factset))
    impacts.extend(_etf_strategy(sector))
    impacts.extend(_acquirer_strategy(event_type, sector))
    impacts.extend(_keyword_cluster_strategy(storage, keywords, lookback_hours))
    impacts = [impact for impact in impacts if impact["symbol"] != primary.symbol]
    return _dedupe(impacts)[:15]
