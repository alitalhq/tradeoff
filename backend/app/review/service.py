"""Write rule reviews for a portfolio and assemble its report card. Reads stop at the session clock."""

import re
from datetime import timedelta
from decimal import Decimal

import psycopg

from app.review.rules import POST_MOVE_BARS, RUN_UP_BARS, Finding, summary_findings, trade_findings
from app.review.trades import ClosedTrade, closed_trades

NEWS_WINDOW = timedelta(days=3)
NEWS_LINKS = 5
LINE = re.compile(r"^\[(?P<code>[a-z_]+)\] (?P<text>.*)$")

CONTEXT_SQL = """
SELECT s.id AS session_id, s.sim_time, s.start_at, s.bar_timeframe, p.id AS portfolio_id
FROM portfolio p JOIN sim_session s ON s.id = p.session_id WHERE p.id = %s
"""

# The close of the Nth session bar starting at the sale, if it has already closed by the clock.
AFTER_SQL = """
SELECT b.close FROM price_bar b
WHERE b.asset_id = %(asset)s AND b.timeframe = %(tf)s AND b.bar_start >= %(at)s AND b.bar_end <= %(clock)s
ORDER BY b.bar_start OFFSET %(n)s LIMIT 1
"""

BEFORE_SQL = """
SELECT b.close FROM price_bar b
WHERE b.asset_id = %(asset)s AND b.timeframe = %(tf)s AND b.bar_end <= %(at)s
ORDER BY b.bar_start DESC LIMIT %(n)s
"""

HELD_BARS_SQL = """
SELECT count(*) AS n FROM price_bar b
WHERE b.asset_id = %(asset)s AND b.timeframe = %(tf)s AND b.bar_start >= %(open)s AND b.bar_start <= %(close)s
"""

NEWS_SQL = """
SELECT n.id FROM news n JOIN news_asset na ON na.news_id = n.id
WHERE na.asset_id = %(asset)s AND n.published_at > %(from)s AND n.published_at <= %(at)s
  AND n.published_at <= %(clock)s
ORDER BY n.published_at DESC, n.id DESC LIMIT %(n)s
"""

UPSERT_SQL = """
INSERT INTO trade_review (portfolio_id, asset_id, open_fill_id, close_fill_id, review_type, pnl, post_move_pct, body)
VALUES (%s, %s, %s, %s, 'rule', %s, %s, %s)
ON CONFLICT (close_fill_id, review_type) DO UPDATE
SET pnl = EXCLUDED.pnl, post_move_pct = EXCLUDED.post_move_pct, body = EXCLUDED.body, open_fill_id = EXCLUDED.open_fill_id
RETURNING id
"""


def encode(findings: list[Finding]) -> str:
    return "\n".join(f"[{f.code}] {f.text}" for f in findings)


def decode(body: str) -> list[Finding]:
    out = []
    for line in body.splitlines():
        m = LINE.match(line)
        out.append(Finding(m["code"], m["text"]) if m else Finding("note", line))
    return out


def _pct(new: Decimal | None, old: Decimal | None) -> Decimal | None:
    if new is None or not old:
        return None
    return ((new / old - 1) * 100).quantize(Decimal("0.0001"))


def _review(conn, ctx: dict, t: ClosedTrade) -> tuple[Decimal | None, list[Finding], list[int]]:
    tf, clock = ctx["bar_timeframe"], ctx["sim_time"]
    after = conn.execute(AFTER_SQL, {"asset": t.asset_id, "tf": tf, "at": t.closed_at, "clock": clock,
                                     "n": POST_MOVE_BARS - 1}).fetchone()
    post = _pct(after["close"], t.exit_price) if after else None
    closes = [r["close"] for r in conn.execute(BEFORE_SQL, {"asset": t.asset_id, "tf": tf, "at": t.opened_at,
                                                            "n": RUN_UP_BARS + 1}).fetchall()]
    run_up = _pct(closes[0], closes[-1]) if len(closes) == RUN_UP_BARS + 1 else None
    held = conn.execute(HELD_BARS_SQL, {"asset": t.asset_id, "tf": tf, "open": t.opened_at,
                                        "close": t.closed_at}).fetchone()["n"]
    news = [r["id"] for r in conn.execute(NEWS_SQL, {"asset": t.asset_id, "from": t.opened_at - NEWS_WINDOW,
                                                     "at": t.opened_at, "clock": clock, "n": NEWS_LINKS}).fetchall()]
    return post, trade_findings(t.pnl, t.pnl_pct, post, run_up, len(news), held), news


def refresh_reviews(conn: psycopg.Connection, portfolio_id: int) -> int:
    """(Re)write one rule review per closing fill. Returns how many trades were reviewed."""
    ctx = conn.execute(CONTEXT_SQL, (portfolio_id,)).fetchone()
    trades = closed_trades(conn, portfolio_id)
    for t in trades:
        post, findings, news = _review(conn, ctx, t)
        review_id = conn.execute(UPSERT_SQL, (portfolio_id, t.asset_id, t.open_fill_id, t.close_fill_id, t.pnl,
                                              post, encode(findings))).fetchone()["id"]
        conn.execute("DELETE FROM trade_review_news WHERE review_id = %s", (review_id,))
        if news:
            conn.execute("INSERT INTO trade_review_news (review_id, news_id) SELECT %s, unnest(%s::bigint[])",
                         (review_id, news))
    return len(trades)


def benchmark_pct(conn: psycopg.Connection, ctx: dict) -> Decimal | None:
    """Equal-weight buy and hold of the session's universe (or the assets traded), split-adjusted."""
    assets = [r["asset_id"] for r in conn.execute(
        "SELECT asset_id FROM session_asset WHERE session_id = %s "
        "UNION SELECT o.asset_id FROM trade_order o WHERE o.portfolio_id = %s AND NOT EXISTS "
        "(SELECT 1 FROM session_asset WHERE session_id = %s)",
        (ctx["session_id"], ctx["portfolio_id"], ctx["session_id"])).fetchall()]
    returns = []
    for asset in assets:
        first = conn.execute(
            "SELECT close FROM price_bar WHERE asset_id = %s AND timeframe = %s AND bar_end <= %s "
            "ORDER BY bar_start DESC LIMIT 1", (asset, ctx["bar_timeframe"], ctx["start_at"])).fetchone() \
            or conn.execute(
            "SELECT open AS close FROM price_bar WHERE asset_id = %s AND timeframe = %s AND bar_start >= %s "
            "AND bar_end <= %s ORDER BY bar_start LIMIT 1",
            (asset, ctx["bar_timeframe"], ctx["start_at"], ctx["sim_time"])).fetchone()
        last = conn.execute("SELECT latest_price_as_of(%s, %s) AS p", (ctx["session_id"], asset)).fetchone()["p"]
        if not first or not last:
            continue
        splits = conn.execute(
            "SELECT coalesce(exp(sum(ln(ratio))), 1) AS r FROM corporate_action WHERE asset_id = %s "
            "AND action_type = 'split' AND effective_at > %s AND effective_at <= %s",
            (asset, ctx["start_at"], ctx["sim_time"])).fetchone()["r"]
        returns.append(last * Decimal(str(splits)) / first["close"] - 1)
    if not returns:
        return None
    return (sum(returns) / len(returns) * 100).quantize(Decimal("0.01"))


REVIEWS_SQL = """
SELECT r.id, r.asset_id, a.symbol, a.name, r.open_fill_id, r.close_fill_id, r.pnl, r.post_move_pct, r.body,
       fo.filled_at_sim AS opened_at, fc.filled_at_sim AS closed_at, fc.quantity, fc.price AS exit_price,
       l.body AS comment
FROM trade_review r
JOIN asset a ON a.id = r.asset_id
JOIN fill fo ON fo.id = r.open_fill_id
JOIN fill fc ON fc.id = r.close_fill_id
LEFT JOIN trade_review l ON l.close_fill_id = r.close_fill_id AND l.review_type = 'llm'
WHERE r.portfolio_id = %s AND r.review_type = 'rule'
ORDER BY fc.filled_at_sim DESC, r.id DESC
"""


def report(conn: psycopg.Connection, portfolio_id: int) -> dict:
    ctx = conn.execute(CONTEXT_SQL, (portfolio_id,)).fetchone()
    card = conn.execute("SELECT * FROM portfolio_scorecard(%s)", (portfolio_id,)).fetchone()
    reviews = []
    for r in conn.execute(REVIEWS_SQL, (portfolio_id,)).fetchall():
        findings = decode(r.pop("body"))
        r["findings"] = [{"code": f.code, "text": f.text} for f in findings]
        r["codes"] = {f.code for f in findings}
        r["news"] = conn.execute(
            "SELECT n.id, n.source, n.headline, n.summary, n.url, n.published_at FROM trade_review_news rn "
            "JOIN news n ON n.id = rn.news_id WHERE rn.review_id = %s ORDER BY n.published_at DESC", (r["id"],),
        ).fetchall()
        reviews.append(r)
    bench = benchmark_pct(conn, ctx)
    summary = summary_findings(card, reviews, bench)
    for r in reviews:
        r.pop("codes")
    comment = conn.execute(
        "SELECT c.body, c.as_of_sim, c.created_at, m.model_code FROM report_comment c "
        "JOIN llm_model m ON m.id = c.model_id WHERE c.portfolio_id = %s ORDER BY c.id DESC LIMIT 1",
        (portfolio_id,)).fetchone()
    return {"as_of": ctx["sim_time"], "scorecard": card, "benchmark_pct": bench,
            "summary": [{"code": f.code, "text": f.text} for f in summary], "trades": reviews, "comment": comment}


def equity_curve(conn: psycopg.Connection, portfolio_id: int) -> list[dict]:
    return conn.execute("SELECT at, equity FROM portfolio_equity_curve(%s)", (portfolio_id,)).fetchall()
