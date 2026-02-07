from __future__ import annotations

import logging
from typing import Any


logger = logging.getLogger(__name__)


def score_event(
    event_confidence: float,
    novelty: float,
    market_validation: dict[str, Any] | None,
    impact_breadth: int,
    source_credibility: float,
) -> float:
    confidence_score = min(30.0, event_confidence * 30.0)
    novelty_score = min(15.0, novelty * 15.0)
    credibility_score = min(15.0, source_credibility * 15.0)
    market_score = 0.0
    if market_validation:
        r5 = market_validation.get("r5")
        vol_ratio = market_validation.get("vol_ratio_5")
        if r5 is not None:
            market_score += min(15.0, abs(r5) * 100)
        if vol_ratio is not None:
            market_score += min(10.0, max(0.0, (vol_ratio - 1.0) * 5))
    asymmetry_score = min(15.0, impact_breadth * 1.5)
    total = confidence_score + novelty_score + credibility_score + market_score + asymmetry_score
    return min(100.0, total)


def source_credibility_from_history(author: str, history_hits: int, denylist: set[str]) -> float:
    if author in denylist:
        return 0.1
    return min(1.0, 0.4 + history_hits * 0.1)
