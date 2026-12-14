"""Recent history for a new live session, so its chart and news feed don't start empty."""

import logging
from datetime import timedelta

from app.db import connect
from app.ingest.alpaca import AlpacaClient, AlpacaError
from app.ingest.store import Counts, store_bars, store_news
from app.live.clock import utcnow

log = logging.getLogger(__name__)

BAR_HISTORY = timedelta(days=4)  # covers a weekend plus a trading day
NEWS_HISTORY = timedelta(days=3)


def backfill(session_id: int, client_factory=AlpacaClient) -> Counts:
    counts = Counts()
    with connect() as conn:
        symbols = [r["symbol"] for r in conn.execute(
            "SELECT a.symbol FROM session_asset sa JOIN asset a ON a.id = sa.asset_id WHERE sa.session_id = %s "
            "ORDER BY a.symbol", (session_id,)).fetchall()]
        if not symbols:
            return counts
        now = utcnow()
        try:
            client = client_factory()
        except AlpacaError as exc:
            log.warning("live backfill skipped: %s", exc)
            return counts
        try:
            with conn.transaction():
                # The newest minute may still be open; the stream delivers it once it closes.
                store_bars(conn, client.bars(symbols, "1m", now - BAR_HISTORY, now - timedelta(minutes=1)), counts)
            with conn.transaction():
                store_news(conn, client.news(symbols, now - NEWS_HISTORY, now), counts)
        except AlpacaError as exc:
            log.warning("live backfill for session %s failed: %s", session_id, exc)
        finally:
            client.close()
    return counts
