from __future__ import annotations

import logging
from datetime import datetime, timedelta

import pandas as pd
import streamlit as st

from config import SETTINGS
from marketdata_massive import MassiveClient
from storage import Storage


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


st.set_page_config(page_title="Opportunity Engine", layout="wide")

storage = Storage(SETTINGS.db_path)
market = MassiveClient(SETTINGS.massive_api_key)


def _parse_time(value: str) -> datetime:
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return datetime.utcnow()


def _load_chart(symbol: str, event_time: datetime) -> pd.DataFrame:
    if not SETTINGS.massive_api_key:
        return pd.DataFrame()
    start = event_time - timedelta(minutes=10)
    end = event_time + timedelta(minutes=30)
    data = market.get_aggregates(symbol, start, end)
    if not data:
        return pd.DataFrame()
    df = pd.DataFrame(data)
    df["timestamp"] = pd.to_datetime(df["t"], unit="ms")
    return df[["timestamp", "c"]].rename(columns={"c": "close"})


st.title("Opportunity Engine Event Tape")

with st.sidebar:
    st.header("Filters")
    event_type = st.selectbox(
        "Event type",
        ["all", "ma", "activist", "earnings", "regulation", "distress", "macro", "crypto"],
    )
    min_score = st.slider("Min score", 0, 100, 40)
    since_hours = st.slider("Lookback hours", 1, 24, 6)

if "watchlist" not in st.session_state:
    st.session_state.watchlist = set()


events = storage.fetch_events(event_type, float(min_score), since_hours)

st.subheader("Event Tape")
if not events:
    st.info("No events yet. Start the ingestion process to populate the tape.")
else:
    for event in events:
        expander = st.expander(
            f"{event.event_time} | {event.event_type.upper()} | {event.primary_symbol} | Score {event.score:.1f}",
            expanded=False,
        )
        with expander:
            st.write(event.raw_text)
            st.caption(f"Primary: {event.primary_name} ({event.primary_symbol})")
            event_time = _parse_time(event.event_time)
            chart = _load_chart(event.primary_symbol, event_time)
            if not chart.empty:
                st.line_chart(chart.set_index("timestamp"))
            impacts = storage.fetch_impacts(event.id)
            reactions = storage.fetch_reactions(event.id)
            reactions_by_symbol = {reaction["symbol"]: reaction for reaction in reactions}
            if impacts:
                table_rows = []
                for impact in impacts:
                    reaction = reactions_by_symbol.get(impact["symbol"], {})
                    table_rows.append(
                        {
                            "symbol": impact["symbol"],
                            "category": impact["category"],
                            "reason": impact["reason"],
                            "weight": impact["weight"],
                            "r1": reaction.get("r1"),
                            "r5": reaction.get("r5"),
                            "r15": reaction.get("r15"),
                            "vol_ratio_5": reaction.get("vol_ratio_5"),
                        }
                    )
                st.dataframe(pd.DataFrame(table_rows))
            is_watchlisted = event.primary_symbol in st.session_state.watchlist
            if st.button(
                "Remove from watchlist" if is_watchlisted else "Add to watchlist",
                key=f"watch_{event.id}",
            ):
                if is_watchlisted:
                    st.session_state.watchlist.remove(event.primary_symbol)
                else:
                    st.session_state.watchlist.add(event.primary_symbol)

if st.session_state.watchlist:
    st.sidebar.subheader("Watchlist")
    st.sidebar.write(", ".join(sorted(st.session_state.watchlist)))
