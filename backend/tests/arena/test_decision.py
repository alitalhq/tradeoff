from decimal import Decimal

import pytest

from app.arena.decision import Action, Decision, DecisionError, parse_decision, size_orders
from tests.arena.fixtures import bar_end, build, set_clock
from tests.factories import buy

SYMBOLS = {"TKR_01": 11, "TKR_02": 12}


def test_parse_plain_json():
    d = parse_decision('{"actions": [{"symbol": "TKR_01", "side": "buy", "percent": 25}], '
                       '"rationale": "cheap", "lesson": null}', SYMBOLS)
    assert d.actions == [Action(11, "buy", Decimal("25"))]
    assert d.rationale == "cheap" and d.lesson is None


def test_parse_fenced_json_and_lesson():
    text = '```json\n{"actions": [], "rationale": "wait", "lesson": "Do not chase gaps."}\n```'
    d = parse_decision(text, SYMBOLS)
    assert d.actions == [] and d.lesson == "Do not chase gaps."


def test_blank_lesson_is_none():
    assert parse_decision('{"actions": [], "rationale": "x", "lesson": "  "}', SYMBOLS).lesson is None


@pytest.mark.parametrize("text, reason", [
    ("not json", "invalid_json"),
    ('{"actions": "x", "rationale": "r"}', "invalid_shape"),
    ('{"actions": [{"symbol": "AAPL", "side": "buy", "percent": 10}], "rationale": "r"}', "unknown_symbol"),
    ('{"actions": [{"symbol": "TKR_01", "side": "short", "percent": 10}], "rationale": "r"}', "invalid_side"),
    ('{"actions": [{"symbol": "TKR_01", "side": "buy", "percent": 0}], "rationale": "r"}', "invalid_percent"),
    ('{"actions": [{"symbol": "TKR_01", "side": "buy", "percent": 101}], "rationale": "r"}', "invalid_percent"),
    ('{"actions": [{"symbol": "TKR_01", "side": "buy", "percent": true}], "rationale": "r"}', "invalid_percent"),
])
def test_parse_rejects(text, reason):
    with pytest.raises(DecisionError, match=reason):
        parse_decision(text, SYMBOLS)


def test_parse_rejects_more_than_five_actions():
    actions = ",".join('{"symbol": "TKR_01", "side": "buy", "percent": 1}' for _ in range(6))
    with pytest.raises(DecisionError, match="too_many_actions"):
        parse_decision(f'{{"actions": [{actions}], "rationale": "r"}}', SYMBOLS)


def test_size_buys_from_cash_with_buffer(db):
    c = build(db)
    set_clock(db, c["session"], bar_end(1))  # latest close 51
    orders = size_orders(db, c["competitor"], Decision([Action(c["apple"], "buy", Decimal("50"))], "r", None))
    # 1000 * 50% * 0.99 / 51 = 9.7058...
    assert orders == [(c["apple"], "buy", Decimal("9.7058"))]


def test_second_buy_uses_remaining_cash(db):
    c = build(db)
    set_clock(db, c["session"], bar_end(1))
    orders = size_orders(db, c["competitor"], Decision(
        [Action(c["apple"], "buy", Decimal("100")), Action(c["other"], "buy", Decimal("100"))], "r", None))
    # The second buy only gets the 1% left after the first.
    spent = sum(qty * 51 for _, _, qty in orders)
    assert orders[0][2] == Decimal("19.4117") and spent <= 1000


def test_size_sells_from_holdings(db):
    c = build(db)
    buy(db, c["portfolio"], c["apple"], 3, 50, bar_end(1))
    orders = size_orders(db, c["competitor"], Decision(
        [Action(c["apple"], "sell", Decimal("50")), Action(c["other"], "sell", Decimal("100"))], "r", None))
    assert orders == [(c["apple"], "sell", Decimal("1.5000"))]


def test_full_sell_is_exact(db):
    c = build(db)
    buy(db, c["portfolio"], c["apple"], Decimal("3.3333"), 50, bar_end(1))
    orders = size_orders(db, c["competitor"], Decision([Action(c["apple"], "sell", Decimal("100"))], "r", None))
    assert orders == [(c["apple"], "sell", Decimal("3.3333"))]
