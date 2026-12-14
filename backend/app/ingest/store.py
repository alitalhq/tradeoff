"""Write imported market data. Every write is idempotent, so a range can be imported again safely.

Bars and news that already exist are left untouched: a session may already have seen them, and
rewriting history it has seen would let a replay change under the user's feet.
"""

import json
from collections.abc import Iterable
from contextlib import contextmanager
from dataclasses import dataclass, field
from decimal import Decimal

import psycopg

from app.ingest.alpaca import ActionRow, AssetRow, BarRow, NewsRow

UNCLASSIFIED = "Unclassified"
NEW_YORK = "America/New_York"
PRICE_STEP = Decimal("0.0001")
RATIO_STEP = Decimal("0.000001")
MAX_PRICE = Decimal("9999999999.9999")  # numeric(14,4)


@dataclass
class Counts:
    inserted: int = 0
    skipped: int = 0
    reasons: dict[str, int] = field(default_factory=dict)

    def skip(self, reason: str) -> None:
        self.skipped += 1
        self.reasons[reason] = self.reasons.get(reason, 0) + 1


@contextmanager
def ingest_run(conn: psycopg.Connection, source: str, kind: str, params: dict):
    """Log one import in ingest_run; the row is closed with the counts or the error."""
    run_id = conn.execute("INSERT INTO ingest_run (source, kind, params) VALUES (%s, %s, %s) RETURNING id",
                          (source, kind, json.dumps(params, default=str))).fetchone()["id"]
    conn.commit()
    counts = Counts()
    try:
        yield counts
    except Exception as exc:
        conn.rollback()
        conn.execute("UPDATE ingest_run SET finished_at = now(), inserted = %s, skipped = %s, error = %s "
                     "WHERE id = %s", (counts.inserted, counts.skipped, str(exc)[:500], run_id))
        conn.commit()
        raise
    conn.execute("UPDATE ingest_run SET finished_at = now(), inserted = %s, skipped = %s WHERE id = %s",
                 (counts.inserted, counts.skipped, run_id))
    conn.commit()


def sector_id(conn: psycopg.Connection, name: str) -> int:
    return conn.execute("INSERT INTO sector (name) VALUES (%s) ON CONFLICT (name) DO UPDATE SET name = EXCLUDED.name "
                        "RETURNING id", (name,)).fetchone()["id"]


def exchange_id(conn: psycopg.Connection, code: str, name: str | None = None) -> int:
    return conn.execute(
        "INSERT INTO exchange (code, name, timezone) VALUES (%s, %s, %s) "
        "ON CONFLICT (code) DO UPDATE SET code = EXCLUDED.code RETURNING id",
        (code, name or code, NEW_YORK),
    ).fetchone()["id"]


def asset_ids(conn: psycopg.Connection, symbols: Iterable[str] | None = None) -> dict[str, int]:
    if symbols is None:
        rows = conn.execute("SELECT id, symbol FROM asset").fetchall()
    else:
        rows = conn.execute("SELECT id, symbol FROM asset WHERE symbol = ANY(%s)", (list(symbols),)).fetchall()
    return {r["symbol"]: r["id"] for r in rows}


def store_assets(conn: psycopg.Connection, rows: Iterable[AssetRow], counts: Counts,
                 sector: str = UNCLASSIFIED) -> None:
    """New symbols are inserted; known ones keep their sector but follow the provider's name and status."""
    default_sector = sector_id(conn, sector)
    exchanges: dict[str, int] = {}
    for row in rows:
        if not row.symbol or len(row.symbol) > 32:
            counts.skip("bad_symbol")
            continue
        if row.exchange not in exchanges:
            exchanges[row.exchange] = exchange_id(conn, row.exchange)
        inserted = conn.execute(
            "INSERT INTO asset (symbol, name, sector_id, exchange_id, is_active) VALUES (%s, %s, %s, %s, %s) "
            "ON CONFLICT (symbol) DO UPDATE SET name = EXCLUDED.name, is_active = EXCLUDED.is_active "
            "RETURNING (xmax = 0) AS inserted",
            (row.symbol, row.name or row.symbol, default_sector, exchanges[row.exchange], row.active),
        ).fetchone()["inserted"]
        if inserted:
            counts.inserted += 1
        else:
            counts.skip("updated")


def _bar_problem(b: BarRow) -> str | None:
    if min(b.open, b.high, b.low, b.close) <= 0:
        return "non_positive_price"
    if b.high > MAX_PRICE:
        return "price_out_of_range"
    if b.low > min(b.open, b.close) or b.high < max(b.open, b.close):
        return "inconsistent_ohlc"
    if b.volume < 0:
        return "negative_volume"
    return None


def store_bars(conn: psycopg.Connection, rows: Iterable[BarRow], counts: Counts, batch: int = 2000) -> None:
    ids = asset_ids(conn)
    pending: list[tuple] = []

    def flush() -> None:
        if not pending:
            return
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO price_bar (asset_id, timeframe, bar_start, bar_end, open, high, low, close, volume) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) "
                "ON CONFLICT (asset_id, timeframe, bar_start) DO NOTHING RETURNING 1",
                pending, returning=True,
            )
            new = 0
            while True:
                new += len(cur.fetchall())
                if not cur.nextset():
                    break
        counts.inserted += new
        for _ in range(len(pending) - new):
            counts.skip("duplicate")
        pending.clear()

    for b in rows:
        asset_id = ids.get(b.symbol)
        if asset_id is None:
            counts.skip("unknown_symbol")
            continue
        problem = _bar_problem(b)
        if problem:
            counts.skip(problem)
            continue
        q = PRICE_STEP
        pending.append((asset_id, b.timeframe, b.start, b.end, b.open.quantize(q), b.high.quantize(q),
                        b.low.quantize(q), b.close.quantize(q), b.volume))
        if len(pending) >= batch:
            flush()
    flush()


def store_news(conn: psycopg.Connection, rows: Iterable[NewsRow], counts: Counts) -> None:
    ids = asset_ids(conn)
    for n in rows:
        linked = sorted({ids[s] for s in n.symbols if s in ids})
        if not linked:
            counts.skip("no_known_symbol")
            continue
        if not n.headline or not n.url:
            counts.skip("incomplete")
            continue
        row = conn.execute(
            "INSERT INTO news (source, external_id, headline, summary, url, published_at) "
            "VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (source, external_id) DO NOTHING RETURNING id",
            (n.source, n.external_id, n.headline, n.summary, n.url, n.published_at),
        ).fetchone()
        if row is None:
            counts.skip("duplicate")
            continue
        conn.execute("INSERT INTO news_asset (news_id, asset_id) SELECT %s, unnest(%s::bigint[])", (row["id"], linked))
        counts.inserted += 1


def store_corporate_actions(conn: psycopg.Connection, rows: Iterable[ActionRow], counts: Counts) -> None:
    ids = asset_ids(conn)
    for a in rows:
        asset_id = ids.get(a.symbol)
        if asset_id is None:
            counts.skip("unknown_symbol")
            continue
        ratio = a.ratio.quantize(RATIO_STEP) if a.ratio is not None else None
        amount = a.amount.quantize(PRICE_STEP) if a.amount is not None else None
        if (ratio is not None and ratio <= 0) or (amount is not None and amount <= 0):
            counts.skip("non_positive")
            continue
        row = conn.execute(
            "INSERT INTO corporate_action (asset_id, action_type, effective_at, ratio, amount) "
            "VALUES (%s, %s, %s, %s, %s) ON CONFLICT (asset_id, action_type, effective_at) DO NOTHING RETURNING id",
            (asset_id, a.action_type, a.effective_at, ratio, amount),
        ).fetchone()
        if row is None:
            counts.skip("duplicate")
        else:
            counts.inserted += 1
