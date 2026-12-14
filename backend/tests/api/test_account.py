from tests.factories import seed_crypto


def test_account_opens_once_with_the_starting_cash(client, auth, committed):
    coins = seed_crypto(committed)
    first = client.get("/api/account", headers=auth)
    assert first.status_code == 200
    body = first.json()
    assert (body["mode"], body["status"], body["is_main"], body["initial_cash"]) == ("live", "running", True, "10000.00")
    assert body["end_at"] is None and body["bar_timeframe"] == "1m"
    assert sorted(body["asset_ids"]) == sorted(coins.values())
    assert client.get("/api/account", headers=auth).json()["id"] == body["id"]


def test_reset_closes_the_account_and_opens_a_new_one(client, auth, committed):
    seed_crypto(committed)
    old = client.get("/api/account", headers=auth).json()["id"]
    new = client.post("/api/account/reset", headers=auth)
    assert new.status_code == 200 and new.json()["id"] != old
    assert client.get(f"/api/sessions/{old}", headers=auth).json()["status"] == "finished"
    listed = {s["id"]: s["is_main"] for s in client.get("/api/sessions", headers=auth).json()}
    assert listed == {old: True, new.json()["id"]: True}


def test_quotes_list_every_coin_with_a_price_once_known(client, auth, committed):
    coins = seed_crypto(committed)
    committed.execute("INSERT INTO live_quote (asset_id, price, open_24h, quoted_at) VALUES (%s, 50000, 49000, now())",
                      (coins["BTC"],))
    rows = {q["symbol"]: q for q in client.get("/api/market/quotes", headers=auth).json()}
    assert set(rows) == set(coins)
    assert rows["BTC"]["price"] == "50000.0000" and rows["BTC"]["open_24h"] == "49000.0000"
    assert rows["ETH"]["price"] is None


def test_account_needs_a_login(client):
    assert client.get("/api/account").status_code == 401
    assert client.get("/api/market/quotes").status_code == 401


def test_leaderboard_ranks_open_accounts_by_value(client, auth, committed, user):
    from decimal import Decimal

    from tests.factories import login_headers, make_user

    coins = seed_crypto(committed)
    mine = client.get("/api/account", headers=auth).json()
    rival = make_user(committed)
    client.get("/api/account", headers=login_headers(committed, rival))
    # I bought 0.1 BTC at 1000 and the price is now 2000: 9900 cash + 200 = 10100.
    order = committed.execute(
        "INSERT INTO trade_order (portfolio_id, asset_id, side, order_type, quantity, placed_at_sim) "
        "SELECT %s, %s, 'buy', 'market', 0.1, sim_time FROM sim_session WHERE id = %s RETURNING id, placed_at_sim",
        (mine["portfolio_id"], coins["BTC"], mine["id"])).fetchone()
    committed.execute("INSERT INTO fill (order_id, filled_at_sim, price, quantity) VALUES (%s, %s, 1000, 0.1)",
                      (order["id"], order["placed_at_sim"]))
    committed.execute("INSERT INTO live_quote (asset_id, price, open_24h, quoted_at) VALUES (%s, 2000, 2000, %s)",
                      (coins["BTC"], order["placed_at_sim"]))
    rows = client.get("/api/leaderboard", headers=auth).json()
    assert [(r["rank"], r["equity"], r["return_pct"], r["is_me"]) for r in rows] == [
        (1, "10100.00", "1.00", True), (2, "10000.00", "0.00", False)]
    assert Decimal(rows[0]["return_pct"]) == 1
