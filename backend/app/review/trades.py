"""Closed trades from the fill ledger, on the same average-cost basis as the `position` view.

A trade opens with the first buy after the holding was flat and each sell closes part of it. A split
changes the quantity, not the cost, so the average cost per share follows it.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

import psycopg

CENT = Decimal("0.01")

LEDGER_SQL = """
SELECT o.asset_id, f.filled_at_sim AS at, 1 AS seq, f.id AS fill_id, o.side::text AS side,
       f.quantity AS qty, f.price, f.fee
FROM fill f JOIN trade_order o ON o.id = f.order_id
WHERE o.portfolio_id = %(pid)s
UNION ALL
-- Splits apply before a fill at the same instant: apply_corporate_actions counts fills strictly before.
SELECT ca.asset_id, ap.applied_at_sim, 0, NULL, 'split', ap.qty_delta, NULL, NULL
FROM corporate_action_applied ap JOIN corporate_action ca ON ca.id = ap.corporate_action_id
WHERE ap.portfolio_id = %(pid)s AND ca.action_type = 'split'
ORDER BY at, seq, fill_id
"""


@dataclass(frozen=True)
class ClosedTrade:
    asset_id: int
    open_fill_id: int
    close_fill_id: int
    opened_at: datetime
    closed_at: datetime
    quantity: Decimal
    avg_cost: Decimal
    exit_price: Decimal
    pnl: Decimal

    @property
    def cost_basis(self) -> Decimal:
        return self.avg_cost * self.quantity

    @property
    def pnl_pct(self) -> Decimal:
        return self.pnl / self.cost_basis * 100 if self.cost_basis else Decimal(0)


@dataclass
class _Holding:
    qty: Decimal = Decimal(0)
    cost: Decimal = Decimal(0)
    open_fill_id: int | None = None
    opened_at: datetime | None = None


def closed_trades(conn: psycopg.Connection, portfolio_id: int) -> list[ClosedTrade]:
    holdings: dict[int, _Holding] = defaultdict(_Holding)
    trades: list[ClosedTrade] = []
    for e in conn.execute(LEDGER_SQL, {"pid": portfolio_id}).fetchall():
        h = holdings[e["asset_id"]]
        if e["side"] == "split":
            h.qty += e["qty"]
        elif e["side"] == "buy":
            if h.qty <= 0:
                h.qty, h.cost, h.open_fill_id, h.opened_at = Decimal(0), Decimal(0), e["fill_id"], e["at"]
            h.qty += e["qty"]
            h.cost += e["price"] * e["qty"] + e["fee"]
        elif h.qty > 0:
            avg = h.cost / h.qty
            basis = avg * e["qty"]
            pnl = (e["price"] * e["qty"] - e["fee"] - basis).quantize(CENT, ROUND_HALF_UP)
            trades.append(ClosedTrade(e["asset_id"], h.open_fill_id, e["fill_id"], h.opened_at, e["at"], e["qty"],
                                      avg.quantize(Decimal("0.0001"), ROUND_HALF_UP), e["price"], pnl))
            h.cost -= basis
            h.qty -= e["qty"]
            if h.qty <= 0:
                holdings[e["asset_id"]] = _Holding()
    return trades
