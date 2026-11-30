"""Turn an agent's reply into validated actions and then into order quantities."""

import json
import re
from dataclasses import dataclass
from decimal import ROUND_DOWN, Decimal, InvalidOperation

import psycopg

MAX_ACTIONS = 5
CASH_BUFFER = Decimal("0.99")  # buys are sized on the last close but fill at the next open
QTY_STEP = Decimal("0.0001")
FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.I)


class DecisionError(Exception):
    REASONS = frozenset({"invalid_json", "invalid_shape", "too_many_actions", "unknown_symbol",
                         "invalid_side", "invalid_percent"})

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class Action:
    asset_id: int
    side: str
    percent: Decimal


@dataclass(frozen=True)
class Decision:
    actions: list[Action]
    rationale: str
    lesson: str | None


def parse_decision(text: str, symbols: dict[str, int]) -> Decision:
    try:
        data = json.loads(FENCE.sub("", text.strip()))
    except ValueError as exc:
        raise DecisionError("invalid_json") from exc
    if not isinstance(data, dict) or not isinstance(data.get("actions"), list):
        raise DecisionError("invalid_shape")
    if len(data["actions"]) > MAX_ACTIONS:
        raise DecisionError("too_many_actions")
    actions = []
    for item in data["actions"]:
        if not isinstance(item, dict):
            raise DecisionError("invalid_shape")
        symbol = item.get("symbol")
        if symbol not in symbols:
            raise DecisionError("unknown_symbol")
        if item.get("side") not in ("buy", "sell"):
            raise DecisionError("invalid_side")
        raw = item.get("percent")
        if isinstance(raw, bool) or not isinstance(raw, (int, float, str)):
            raise DecisionError("invalid_percent")
        try:
            percent = Decimal(str(raw))
        except InvalidOperation as exc:
            raise DecisionError("invalid_percent") from exc
        if not Decimal(1) <= percent <= Decimal(100):
            raise DecisionError("invalid_percent")
        actions.append(Action(symbols[symbol], item["side"], percent))
    rationale = str(data.get("rationale") or "")[:2000]
    lesson = data.get("lesson")
    lesson = lesson.strip()[:500] if isinstance(lesson, str) and lesson.strip() else None
    return Decision(actions, rationale, lesson)


def size_orders(conn: psycopg.Connection, competitor_id: int, decision: Decision) -> list[tuple[int, str, Decimal]]:
    """(asset_id, side, quantity) for each action; actions that size to zero are dropped."""
    row = conn.execute(
        "SELECT p.id AS portfolio_id, p.session_id, p.cash FROM competitor c JOIN portfolio p ON p.id = c.portfolio_id "
        "WHERE c.id = %s", (competitor_id,),
    ).fetchone()
    held = {r["asset_id"]: r["net_qty"] for r in conn.execute(
        "SELECT asset_id, net_qty FROM position WHERE portfolio_id = %s", (row["portfolio_id"],)).fetchall()}
    cash = row["cash"]
    orders = []
    for action in decision.actions:
        if action.side == "sell":
            qty = held.get(action.asset_id, Decimal(0))
            if action.percent < 100:
                qty = (qty * action.percent / 100).quantize(QTY_STEP, ROUND_DOWN)
        else:
            price = conn.execute("SELECT latest_price_as_of(%s, %s) AS p",
                                 (row["session_id"], action.asset_id)).fetchone()["p"]
            if not price:
                continue
            qty = (cash * action.percent / 100 * CASH_BUFFER / price).quantize(QTY_STEP, ROUND_DOWN)
            cash -= qty * price
        if qty > 0:
            orders.append((action.asset_id, action.side, qty))
    return orders
