from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.review.rules import trade_findings
from app.review.service import decode, encode, refresh_reviews, report
from app.review.trades import closed_trades
from tests.factories import (apply_actions, buy, make_asset, make_bar, make_news, make_portfolio, make_session,
                             make_split, make_user, sell)

D0 = datetime(2021, 3, 1, 21, 0, tzinfo=timezone.utc)
DAY = timedelta(days=1)


def d(n: int) -> datetime:
    return D0 + n * DAY


@pytest.fixture
def s(db):
    user = make_user(db)
    session = make_session(db, user, D0, end=d(60))
    portfolio = make_portfolio(db, session, user)
    asset = make_asset(db)
    return {"user": user, "session": session, "portfolio": portfolio, "asset": asset}


def bars(db, asset, closes: dict[int, float]):
    for day, close in closes.items():
        make_bar(db, asset, d(day), open_=close, close=close)


def set_clock(db, session, at):
    db.execute("UPDATE sim_session SET sim_time = %s WHERE id = %s", (at, session))


def test_average_cost_pairing_with_split(db, s):
    p, a = s["portfolio"], s["asset"]
    first = buy(db, p, a, 10, 100, d(1))
    buy(db, p, a, 10, 110, d(2))
    sell(db, p, a, 5, 120, d(3))
    make_split(db, a, d(4), 2)
    apply_actions(db, s["session"], d(3), d(4))
    sell(db, p, a, 30, 60, d(5))
    reopen = buy(db, p, a, 1, 50, d(6))
    sell(db, p, a, 1, 40, d(7))

    trades = closed_trades(db, p)
    assert [t.pnl for t in trades] == [Decimal("75.00"), Decimal("225.00"), Decimal("-10.00")]
    assert trades[1].avg_cost == Decimal("52.5000")
    fill_of = lambda order: db.execute("SELECT id FROM fill WHERE order_id = %s", (order,)).fetchone()["id"]
    assert trades[0].open_fill_id == trades[1].open_fill_id == fill_of(first)
    assert trades[2].open_fill_id == fill_of(reopen)


def test_post_move_waits_for_bars_and_never_reads_past_clock(db, s):
    p, a = s["portfolio"], s["asset"]
    bars(db, a, {0: 100, 1: 100, 2: 105, 3: 110, 4: 112, 5: 115, 6: 118, 7: 121, 8: 150})
    buy(db, p, a, 10, 100, d(1))
    sell(db, p, a, 10, 110, d(3))
    set_clock(db, s["session"], d(6))  # only bars starting d3 and d4 have closed

    refresh_reviews(db, p)
    card = report(db, p)
    trade = card["trades"][0]
    assert trade["post_move_pct"] is None
    assert {"code": "pending", "text": trade["findings"][1]["text"]} in trade["findings"]

    set_clock(db, s["session"], d(8))  # fifth bar from the sale (d7, close 121) has closed; d8 has not
    refresh_reviews(db, p)
    trade = report(db, p)["trades"][0]
    assert trade["post_move_pct"] == Decimal("10.0000")
    assert "early_exit" in {f["code"] for f in trade["findings"]}


def test_refresh_is_idempotent_and_links_prior_news(db, s):
    p, a = s["portfolio"], s["asset"]
    bars(db, a, {i: 100 for i in range(10)})
    before = make_news(db, d(1) - timedelta(hours=5), [a], headline="Before the buy")
    make_news(db, d(1) - 5 * DAY, [a], headline="Too old")
    buy(db, p, a, 1, 100, d(1))
    make_news(db, d(2), [a], headline="After the buy")
    sell(db, p, a, 1, 90, d(3))

    refresh_reviews(db, p)
    refresh_reviews(db, p)
    rows = db.execute("SELECT count(*) AS n FROM trade_review WHERE portfolio_id = %s", (p,)).fetchone()["n"]
    assert rows == 1
    trade = report(db, p)["trades"][0]
    assert [n["id"] for n in trade["news"]] == [before]


def test_scorecard_and_benchmark(db, s):
    p, a = s["portfolio"], s["asset"]
    bars(db, a, {0: 100, 1: 100, 2: 104, 3: 110, 4: 90, 5: 95})
    buy(db, p, a, 10, 100, d(1))
    sell(db, p, a, 10, 110, d(3))
    buy(db, p, a, 10, 100, d(4))
    set_clock(db, s["session"], d(6))
    refresh_reviews(db, p)
    card = report(db, p)
    sc = card["scorecard"]
    assert sc["cash"] == Decimal("9100.00")
    assert sc["market_value"] == Decimal("950.00")  # 10 shares at the d5 close
    assert sc["equity"] == Decimal("10050.00") and sc["return_pct"] == Decimal("0.50")
    assert sc["realized_pnl"] == Decimal("100.00") and sc["wins"] == 1 and sc["win_rate_pct"] == Decimal("100.00")
    assert sc["orders_placed"] == 3 and sc["orders_filled"] == 3
    # Buy and hold from the last close before the start (d0 bar not closed yet → first open, 100) to 95.
    assert card["benchmark_pct"] == Decimal("-5.00")
    assert {f["code"] for f in card["summary"]} >= {"benchmark"}


def test_equity_curve_tracks_holdings(db, s):
    p, a = s["portfolio"], s["asset"]
    bars(db, a, {0: 100, 1: 100, 2: 120, 3: 80})
    buy(db, p, a, 10, 100, d(1))
    set_clock(db, s["session"], d(4))
    curve = db.execute("SELECT at, equity FROM portfolio_equity_curve(%s)", (p,)).fetchall()
    by_time = {r["at"]: r["equity"] for r in curve}
    assert by_time[D0] == Decimal("10000.00")
    assert by_time[d(3)] == Decimal("10200.00")  # bar d2 closed at 120
    assert by_time[d(4)] == Decimal("9800.00")
    dd = db.execute("SELECT max_drawdown_pct FROM portfolio_scorecard(%s)", (p,)).fetchone()["max_drawdown_pct"]
    assert dd == Decimal("3.92")  # 9800 / 10200


def test_findings_codes():
    codes = lambda **kw: [f.code for f in trade_findings(**kw)]
    base = dict(pnl=Decimal(-200), pnl_pct=Decimal(-12), post_move_pct=Decimal(8), run_up_pct=Decimal(15),
                news_before=0, holding_bars=1)
    assert codes(**base) == ["result", "sold_bottom", "big_loss", "chased", "no_news", "churn"]
    assert codes(**{**base, "pnl": Decimal(50), "pnl_pct": Decimal(5), "post_move_pct": Decimal(-4),
                    "run_up_pct": None, "news_before": 2}) == ["result", "good_exit", "news"]


def test_body_round_trip():
    from app.review.rules import Finding

    findings = [Finding("result", "Gained $1.00"), Finding("no_news", "No news")]
    assert decode(encode(findings)) == findings
    assert decode("free text")[0].code == "note"
