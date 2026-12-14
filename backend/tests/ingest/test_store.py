from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.ingest.__main__ import parse_args, run
from app.ingest.alpaca import ActionRow, AlpacaError, AssetRow, BarRow, NewsRow
from app.ingest.store import (Counts, ingest_run, store_assets, store_bars, store_corporate_actions,
                              store_news)
from tests.factories import make_asset

T = datetime(2024, 3, 4, 14, 30, tzinfo=timezone.utc)
H = timedelta(hours=1)


def bar(symbol, start=T, o=10, h=11, l=9, c=10.5, v=100, timeframe="1h"):
    return BarRow(symbol, timeframe, start, start + H, Decimal(str(o)), Decimal(str(h)), Decimal(str(l)),
                  Decimal(str(c)), v)


def count(db, sql, *params):
    return db.execute(sql, params).fetchone()["n"]


def test_assets_inserted_then_updated(db):
    counts = Counts()
    store_assets(db, [AssetRow("ZZTOP", "Zz Top Inc", "NASDAQ", True),
                      AssetRow("NEWEX", "New Exchange Co", "BATS", True)], counts)
    assert counts.inserted == 2
    assert count(db, "SELECT count(*) AS n FROM exchange WHERE code = 'BATS'") == 1

    again = Counts()
    store_assets(db, [AssetRow("ZZTOP", "Zz Top Holdings", "NASDAQ", False)], again)
    assert again.inserted == 0 and again.reasons == {"updated": 1}
    row = db.execute("SELECT name, is_active FROM asset WHERE symbol = 'ZZTOP'").fetchone()
    assert row == {"name": "Zz Top Holdings", "is_active": False}


def test_bars_are_idempotent_and_never_rewritten(db):
    make_asset(db, "IDEM")
    counts = Counts()
    store_bars(db, [bar("IDEM"), bar("IDEM", T + H)], counts)
    assert counts.inserted == 2

    again = Counts()
    store_bars(db, [bar("IDEM", c=10.9)], again)
    assert again.inserted == 0 and again.reasons == {"duplicate": 1}
    close = db.execute("SELECT close FROM price_bar b JOIN asset a ON a.id = b.asset_id "
                       "WHERE a.symbol = 'IDEM' AND bar_start = %s", (T,)).fetchone()["close"]
    assert close == Decimal("10.5")


def test_bad_bars_skipped_not_fatal(db):
    make_asset(db, "BAD")
    counts = Counts()
    store_bars(db, [bar("BAD", l=0), bar("BAD", T + H, h=10), bar("NOPE"), bar("BAD", T + 2 * H)], counts)
    assert counts.inserted == 1
    assert counts.reasons == {"non_positive_price": 1, "inconsistent_ohlc": 1, "unknown_symbol": 1}


def test_bars_batched(db):
    make_asset(db, "BATCH")
    counts = Counts()
    store_bars(db, (bar("BATCH", T + i * H) for i in range(25)), counts, batch=10)
    assert counts.inserted == 25


def test_news_linked_to_known_assets_only(db):
    a = make_asset(db, "NEWSA")
    counts = Counts()
    store_news(db, [
        NewsRow("benzinga", "1", "Both", "", "https://x", T, ("NEWSA", "UNKNOWN")),
        NewsRow("benzinga", "2", "None", "", "https://x", T, ("UNKNOWN",)),
        NewsRow("benzinga", "1", "Both again", "", "https://x", T, ("NEWSA",)),
    ], counts)
    assert counts.inserted == 1 and counts.reasons == {"no_known_symbol": 1, "duplicate": 1}
    assert count(db, "SELECT count(*) AS n FROM news_asset WHERE asset_id = %s", a) == 1


def test_corporate_actions_idempotent(db):
    make_asset(db, "SPLT")
    rows = [ActionRow("SPLT", "split", T, Decimal(4), None), ActionRow("SPLT", "dividend", T, None, Decimal("0.2"))]
    counts = Counts()
    store_corporate_actions(db, rows, counts)
    store_corporate_actions(db, rows, counts)
    assert counts.inserted == 2 and counts.reasons == {"duplicate": 2}


def test_ingest_run_records_counts_and_errors(committed):
    with ingest_run(committed, "alpaca", "bars", {"symbols": ["A"]}) as counts:
        counts.inserted = 3
    with pytest.raises(RuntimeError):
        with ingest_run(committed, "alpaca", "news", {}):
            raise RuntimeError("boom")
    rows = committed.execute("SELECT kind, inserted, error, finished_at IS NOT NULL AS done FROM ingest_run "
                             "ORDER BY id DESC LIMIT 2").fetchall()
    assert rows == [{"kind": "news", "inserted": 0, "error": "boom", "done": True},
                    {"kind": "bars", "inserted": 3, "error": None, "done": True}]


class FakeClient:
    def __init__(self):
        self.closed = False

    def assets(self):
        return [AssetRow("CLIA", "Cli A", "NYSE", True), AssetRow("CLIB", "Cli B", "NYSE", True)]

    def bars(self, symbols, timeframe, start, end):
        return [bar(s, timeframe=timeframe) for s in symbols]

    def close(self):
        self.closed = True


def test_cli_imports_through_a_client(committed):
    fake = FakeClient()
    counts = run(parse_args(["assets", "--symbols", "clia"]), client_factory=lambda: fake)
    assert counts.inserted == 1 and fake.closed
    counts = run(parse_args(["bars", "--start", "2024-03-01", "--end", "2024-03-31", "--timeframe", "1h"]),
                 client_factory=FakeClient)
    assert counts.inserted == 1  # only the one imported asset
    assert committed.execute("SELECT count(*) AS n FROM ingest_run WHERE kind IN ('assets', 'bars')").fetchone()["n"] >= 2


def test_cli_reports_missing_keys(committed, monkeypatch, capsys):
    from app.ingest import __main__ as cli

    def refuse():
        raise AlpacaError("alpaca_not_configured")

    monkeypatch.setattr(cli, "AlpacaClient", refuse)
    assert cli.main(["assets"]) == 1
    assert "alpaca_not_configured" in capsys.readouterr().err
