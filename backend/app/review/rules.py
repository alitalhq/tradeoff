"""Plain-language findings. Pure functions over numbers, so every threshold is easy to test."""

from dataclasses import dataclass
from decimal import Decimal

POST_MOVE_BARS = 5  # how far after a sale to look, in session bars
RUN_UP_BARS = 5
EARLY_EXIT_PCT = Decimal(5)
FOLLOW_THROUGH_PCT = Decimal(3)
BIG_LOSS_PCT = Decimal(-10)
CHASE_PCT = Decimal(10)
DRAWDOWN_PCT = Decimal(15)


@dataclass(frozen=True)
class Finding:
    code: str
    text: str


def _pct(value: Decimal) -> str:
    return f"{abs(value):.1f}%"


def _money(value: Decimal) -> str:
    return f"${abs(value):,.2f}"


def trade_findings(pnl: Decimal, pnl_pct: Decimal, post_move_pct: Decimal | None, run_up_pct: Decimal | None,
                   news_before: int, holding_bars: int) -> list[Finding]:
    out: list[Finding] = []
    won = pnl > 0
    out.append(Finding("result", f"{'Gained' if won else 'Lost' if pnl < 0 else 'Broke even'} "
                                 f"{_money(pnl)} ({'+' if pnl >= 0 else '-'}{_pct(pnl_pct)}) over {holding_bars} "
                                 f"bar{'s' if holding_bars != 1 else ''}."))
    if post_move_pct is None:
        out.append(Finding("pending", f"Too early to judge the exit: waiting for {POST_MOVE_BARS} bars after the sale."))
    elif won and post_move_pct >= EARLY_EXIT_PCT:
        out.append(Finding("early_exit", f"Sold early: the price rose another {_pct(post_move_pct)} "
                                         f"within {POST_MOVE_BARS} bars."))
    elif won and post_move_pct <= -FOLLOW_THROUGH_PCT:
        out.append(Finding("good_exit", f"Good exit: the price fell {_pct(post_move_pct)} after the sale."))
    elif not won and post_move_pct <= -FOLLOW_THROUGH_PCT:
        out.append(Finding("cut_loss", f"Cut the loss in time: the price kept falling, another {_pct(post_move_pct)}."))
    elif not won and post_move_pct >= EARLY_EXIT_PCT:
        out.append(Finding("sold_bottom", f"Sold near the bottom: the price recovered {_pct(post_move_pct)} "
                                          f"within {POST_MOVE_BARS} bars."))
    if pnl_pct <= BIG_LOSS_PCT:
        out.append(Finding("big_loss", f"Large loss of {_pct(pnl_pct)} on the position. A stop level decided "
                                       "before buying would have capped it."))
    if run_up_pct is not None and run_up_pct >= CHASE_PCT:
        out.append(Finding("chased", f"Bought after a {_pct(run_up_pct)} run-up in {RUN_UP_BARS} bars."))
    if news_before == 0:
        out.append(Finding("no_news", "No news about the stock in the 3 days before buying: the decision was "
                                      "made on price alone."))
    else:
        out.append(Finding("news", f"{news_before} news item{'s' if news_before != 1 else ''} in the 3 days "
                                   "before buying (linked below)."))
    if holding_bars <= 1 and pnl < 0:
        out.append(Finding("churn", "A quick in-and-out trade that lost money."))
    return out


def summary_findings(card: dict, trades: list[dict], benchmark_pct: Decimal | None) -> list[Finding]:
    out: list[Finding] = []
    if card["closed_trades"] == 0:
        out.append(Finding("no_trades", "No closed trades yet. Sell a position to have it reviewed."))
    if benchmark_pct is not None:
        diff = card["return_pct"] - benchmark_pct
        verdict = "beat" if diff > 0 else "trailed"
        out.append(Finding("benchmark", f"Your return of {card['return_pct']:+.2f}% {verdict} buying and holding the "
                                        f"session's stocks ({benchmark_pct:+.2f}%) by {abs(diff):.2f} points."))
    if card["avg_win"] is not None and card["avg_loss"] is not None and abs(card["avg_loss"]) > card["avg_win"] * Decimal("1.5"):
        out.append(Finding("loss_size", f"Your average loss ({_money(card['avg_loss'])}) is much larger than your "
                                        f"average win ({_money(card['avg_win'])}): losers ran too long or winners "
                                        "were cut too soon."))
    losses = sorted((t["pnl"] for t in trades if t["pnl"] < 0))
    if len(losses) >= 2 and losses[0] / sum(losses) > Decimal("0.5"):
        out.append(Finding("one_big_loss", f"One trade made up most of your losses ({_money(losses[0])})."))
    early = sum(1 for t in trades if "early_exit" in t["codes"])
    if early >= 2:
        out.append(Finding("early_exits", f"{early} winning trades kept rising after you sold."))
    if card["orders_rejected"]:
        out.append(Finding("rejected", f"{card['orders_rejected']} order{'s were' if card['orders_rejected'] != 1 else ' was'}"
                                       " rejected (cash, holdings or your period limits)."))
    if card["max_drawdown_pct"] >= DRAWDOWN_PCT:
        out.append(Finding("drawdown", f"At one point your equity was {card['max_drawdown_pct']:.1f}% below its peak."))
    if card["dividends"]:
        out.append(Finding("dividends", f"Dividends added {_money(card['dividends'])} in cash."))
    return out
