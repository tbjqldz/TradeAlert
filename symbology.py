from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

import requests

from config import SETTINGS
from storage import Storage


logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CanonicalInstrument:
    kind: str
    symbol: str
    name: str
    factset_id: str | None
    figi: str | None
    isin: str | None
    currency: str | None
    exchange: str | None


class FactSetClient:
    def __init__(self, api_key: str | None) -> None:
        self.api_key = api_key
        self.base_url = "https://api.factset.com"

    def _headers(self) -> dict[str, str]:
        if not self.api_key:
            return {}
        return {"X-Api-Key": self.api_key}

    def factset_search(self, query: str) -> list[dict[str, Any]]:
        if not self.api_key:
            return []
        url = f"{self.base_url}/symbology/v1/search"
        params = {"query": query}
        try:
            response = requests.get(url, headers=self._headers(), params=params, timeout=10)
            response.raise_for_status()
            payload = response.json()
            return payload.get("data", [])
        except requests.RequestException as exc:
            logger.warning("FactSet search failed: %s", exc)
            return []

    def factset_get_company_profile(self, factset_id: str) -> dict[str, Any]:
        if not self.api_key:
            return {}
        url = f"{self.base_url}/fundamentals/v2/company"
        params = {"ids": factset_id}
        try:
            response = requests.get(url, headers=self._headers(), params=params, timeout=10)
            response.raise_for_status()
            payload = response.json()
            data = payload.get("data", [])
            return data[0] if data else {}
        except requests.RequestException as exc:
            logger.warning("FactSet profile failed: %s", exc)
            return {}

    def factset_get_universe_peers(self, factset_id: str) -> list[dict[str, Any]]:
        if not self.api_key:
            return []
        url = f"{self.base_url}/company/v1/peers"
        params = {"ids": factset_id}
        try:
            response = requests.get(url, headers=self._headers(), params=params, timeout=10)
            response.raise_for_status()
            payload = response.json()
            return payload.get("data", [])
        except requests.RequestException as exc:
            logger.warning("FactSet peers failed: %s", exc)
            return []


def resolve_entity(entity: str, storage: Storage, factset: FactSetClient) -> CanonicalInstrument:
    cached = storage.get_mapping(entity)
    if cached:
        return CanonicalInstrument(**cached)

    candidates = factset.factset_search(entity)
    if candidates:
        best = candidates[0]
        canonical = CanonicalInstrument(
            kind=best.get("assetType", "equity"),
            symbol=best.get("symbol", entity.upper()),
            name=best.get("name", entity.upper()),
            factset_id=best.get("fsymId"),
            figi=best.get("figi"),
            isin=best.get("isin"),
            currency=best.get("currency"),
            exchange=best.get("exchange"),
        )
    else:
        canonical = CanonicalInstrument(
            kind="equity" if entity.isalpha() else "unknown",
            symbol=entity.upper(),
            name=entity.upper(),
            factset_id=None,
            figi=None,
            isin=None,
            currency="USD",
            exchange="US",
        )

    storage.cache_mapping(entity, canonical.__dict__)
    return canonical
