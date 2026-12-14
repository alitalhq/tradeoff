import json
from datetime import datetime, timedelta, timezone

import pytest

from app.arena.crypto import encrypt_key
from app.arena.llm import LlmError, LlmReply
from app.review.commentary import CommentaryError, parse, write_commentary
from app.review.service import refresh_reviews
from tests.factories import buy, make_asset, make_bar, make_model, make_portfolio, make_session, make_user, sell

D0 = datetime(2021, 3, 1, 21, 0, tzinfo=timezone.utc)
DAY = timedelta(days=1)
KEY = "sk-test-commentary-key-123456"


@pytest.fixture
def s(committed):
    db = committed
    user = make_user(db)
    session = make_session(db, user, D0, end=D0 + 60 * DAY)
    portfolio = make_portfolio(db, session, user)
    asset = make_asset(db)
    for i in range(10):
        make_bar(db, asset, D0 + i * DAY, open_=100 + i, close=100 + i)
    buy(db, portfolio, asset, 5, 100, D0 + DAY)
    sell(db, portfolio, asset, 5, 103, D0 + 3 * DAY)
    model = make_model(db, "Anthropic")
    db.execute("INSERT INTO user_api_credential (user_id, provider_id, encrypted_key, key_last4) "
               "SELECT %s, id, %s, '3456' FROM llm_provider WHERE name = 'Anthropic'", (user, encrypt_key(KEY)))
    refresh_reviews(db, portfolio)
    review = db.execute("SELECT id FROM trade_review WHERE portfolio_id = %s", (portfolio,)).fetchone()["id"]
    return {"db": db, "user": user, "session": session, "portfolio": portfolio, "model": model, "review": review}


def reply(payload) -> LlmReply:
    return LlmReply(json.dumps(payload), 120, 40, {})


def test_comment_stored_with_clock_and_per_trade(s):
    seen = {}

    def complete(provider, model, key, system, user, schema=None):
        seen.update(provider=provider, key=key, user=user)
        return reply({"overall": "Solid exit discipline.", "trades": [
            {"review_id": s["review"], "comment": "Reasonable take-profit."}, {"review_id": 999999, "comment": "x"}]})

    write_commentary(s["db"], s["user"], s["portfolio"], s["model"], "tr", complete=complete)
    assert seen["provider"] == "Anthropic" and seen["key"] == KEY
    assert "Write in Turkish." in seen["user"] and f"review_id {s['review']}" in seen["user"]
    comment = s["db"].execute("SELECT body, as_of_sim, prompt_tokens FROM report_comment WHERE portfolio_id = %s",
                              (s["portfolio"],)).fetchone()
    assert comment == {"body": "Solid exit discipline.", "as_of_sim": D0 + 3 * DAY, "prompt_tokens": 120}
    llm_rows = s["db"].execute("SELECT body FROM trade_review WHERE portfolio_id = %s AND review_type = 'llm'",
                               (s["portfolio"],)).fetchall()
    assert llm_rows == [{"body": "Reasonable take-profit."}]


def test_errors_never_carry_the_key(s):
    def complete(*args, **kwargs):
        raise LlmError(f"http_401: invalid key {KEY}")

    with pytest.raises(CommentaryError) as info:
        write_commentary(s["db"], s["user"], s["portfolio"], s["model"], complete=complete)
    assert info.value.reason == "llm_error" and KEY not in info.value.detail


def test_missing_credential(s):
    other = make_model(s["db"], "OpenAI")
    with pytest.raises(CommentaryError, match="credential_missing"):
        write_commentary(s["db"], s["user"], s["portfolio"], other, complete=lambda *a, **k: None)


def test_comment_refused_when_clock_moved_meanwhile(s):
    def complete(*args, **kwargs):
        s["db"].execute("UPDATE sim_session SET sim_time = sim_time + interval '1 day' WHERE id = %s", (s["session"],))
        return reply({"overall": "late", "trades": []})

    with pytest.raises(CommentaryError, match="clock_moved"):
        write_commentary(s["db"], s["user"], s["portfolio"], s["model"], complete=complete)
    assert s["db"].execute("SELECT count(*) AS n FROM report_comment").fetchone()["n"] == 0


def test_comment_time_trigger(s):
    import psycopg

    with pytest.raises(psycopg.errors.RaiseException, match="comment_time_mismatch"):
        s["db"].execute("INSERT INTO report_comment (portfolio_id, model_id, as_of_sim, body) VALUES (%s, %s, %s, 'x')",
                        (s["portfolio"], s["model"], D0 + 30 * DAY))


def test_parse_rejects_bad_replies():
    with pytest.raises(CommentaryError):
        parse("not json", {1})
    with pytest.raises(CommentaryError):
        parse('{"overall": "", "trades": []}', {1})
    assert parse('```json\n{"overall": "ok", "trades": [{"review_id": 1, "comment": " c "}]}\n```', {1}).trades == {1: "c"}
