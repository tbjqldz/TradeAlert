from __future__ import annotations

import logging
import queue
import subprocess
import threading
from datetime import datetime

from config import SETTINGS
from impact import build_impacts
from ingest_bluesky import Post, run_ingestion
from marketdata_massive import MassiveClient, fetch_reaction
from nlp import detect_event
from scoring import score_event
from storage import Storage
from symbology import FactSetClient, resolve_entity


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


class OpportunityEngine:
    def __init__(self) -> None:
        self.storage = Storage(SETTINGS.db_path)
        self.factset = FactSetClient(SETTINGS.factset_api_key)
        self.massive = MassiveClient(SETTINGS.massive_api_key)
        self.queue: queue.Queue[Post] = queue.Queue()

    def ingest_callback(self, post: Post) -> None:
        self.queue.put(post)

    def process_loop(self) -> None:
        while True:
            post = self.queue.get()
            try:
                self._process_post(post)
            except Exception as exc:  # noqa: BLE001
                logger.exception("Failed to process post: %s", exc)
            finally:
                self.queue.task_done()

    def _process_post(self, post: Post) -> None:
        self.storage.upsert_post(
            post_id=post.post_id,
            created_at=post.created_at,
            author=post.author_handle,
            text=post.text,
            raw_json=post.raw_json,
        )
        detection = detect_event(post.text, self.storage, SETTINGS.event_lookback_hours)
        if detection.confidence < 0.2 or detection.event_type == "unknown":
            return
        if not detection.entities:
            return
        primary_entity = detection.entities[0]
        primary = resolve_entity(primary_entity, self.storage, self.factset)
        profile = (
            self.factset.factset_get_company_profile(primary.factset_id)
            if primary.factset_id
            else {}
        )
        sector = profile.get("sector") or profile.get("industry")
        impacts = build_impacts(
            primary=primary,
            event_type=detection.event_type,
            keywords=detection.keywords,
            sector=sector,
            storage=self.storage,
            factset=self.factset,
            lookback_hours=SETTINGS.event_lookback_hours,
        )
        event_time = post.created_at
        reaction_primary = fetch_reaction(primary.symbol, _parse_time(event_time), self.massive)
        market_validation = {
            "r5": reaction_primary.r5,
            "vol_ratio_5": reaction_primary.vol_ratio_5,
        }
        score = score_event(
            event_confidence=detection.confidence,
            novelty=detection.novelty,
            market_validation=market_validation,
            impact_breadth=len(impacts),
            source_credibility=0.6,
        )
        event_id = self.storage.insert_event(
            event_time=event_time,
            event_type=detection.event_type,
            confidence=detection.confidence,
            primary_symbol=primary.symbol,
            primary_name=primary.name,
            raw_text=post.text,
            score=score,
            keywords=detection.keywords,
        )
        self.storage.insert_impacts(event_id, impacts)
        reactions = [reaction_primary.__dict__]
        for impact in impacts:
            reaction = fetch_reaction(impact["symbol"], _parse_time(event_time), self.massive)
            reactions.append(reaction.__dict__)
        self.storage.insert_reactions(event_id, reactions)
        logger.info("Stored event %s for %s", detection.event_type, primary.symbol)


def _parse_time(value: str) -> datetime:
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return datetime.utcnow()


def main() -> None:
    engine = OpportunityEngine()
    worker = threading.Thread(target=engine.process_loop, daemon=True)
    worker.start()
    ingest_thread = threading.Thread(target=run_ingestion, args=(engine.ingest_callback,), daemon=True)
    ingest_thread.start()
    subprocess.run(["streamlit", "run", "app.py"], check=False)


if __name__ == "__main__":
    main()
