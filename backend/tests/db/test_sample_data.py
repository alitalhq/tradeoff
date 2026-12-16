"""The sample data script and the example queries in db/ must keep working with the schema."""

from pathlib import Path

import psycopg
import pytest

from app.ingest.demo import seed_demo
from app.ingest.store import Counts
from app.migrate import apply_migrations, default_migrations_dir
from tests.factories import make_user, seed_crypto

DB_DIR = Path(__file__).resolve().parents[3] / "db"


@pytest.fixture
def sample(tmp_db_conn):
    apply_migrations(tmp_db_conn, default_migrations_dir())
    seed_demo(tmp_db_conn, Counts())
    tmp_db_conn.commit()
    tmp_db_conn.autocommit = True
    tmp_db_conn.execute((DB_DIR / "seed" / "ornek_veri.sql").read_text())
    return tmp_db_conn


def one(conn, sql, *params):
    return conn.execute(sql, params).fetchone()


def test_sample_data_loads_once_and_examples_run(sample):
    # Cash is what the ledger says it should be, for every portfolio.
    off = one(sample, """
        SELECT count(*) AS n FROM portfolio p JOIN sim_session s ON s.id = p.session_id
        WHERE p.cash <> s.initial_cash
            + coalesce((SELECT sum(CASE WHEN o.side = 'buy' THEN -(ceil(f.price * f.quantity * 100) / 100)
                                        ELSE floor(f.price * f.quantity * 100) / 100 END)
                        FROM fill f JOIN trade_order o ON o.id = f.order_id WHERE o.portfolio_id = p.id), 0)
            + coalesce((SELECT sum(cash_delta) FROM corporate_action_applied WHERE portfolio_id = p.id), 0)""")
    assert off["n"] == 0
    statuses = {r["status"] for r in sample.execute("SELECT DISTINCT status FROM trade_order").fetchall()}
    assert statuses == {"filled", "rejected", "cancelled"}

    for i in range(1, 6):
        rows = sample.execute((DB_DIR / "ornekler" / f"sorgu_{i}.sql").read_text()).fetchall()
        assert rows, f"sorgu_{i} returned nothing"
    for i in range(1, 6):
        assert sample.execute((DB_DIR / "ornekler" / f"dml_{i}.sql").read_text()).rowcount > 0, f"dml_{i}"

    with pytest.raises(psycopg.errors.RaiseException, match="zaten yüklü"):
        sample.execute((DB_DIR / "seed" / "ornek_veri.sql").read_text())
    sample.execute("ROLLBACK")


def test_open_main_account_is_idempotent(db):
    seed_crypto(db)
    user = make_user(db)
    first = one(db, "CALL open_main_account(%s)", user)["p_session_id"]
    assert one(db, "CALL open_main_account(%s)", user)["p_session_id"] == first
    assert one(db, "SELECT cash FROM portfolio WHERE session_id = %s", first)["cash"] == 10000


def test_reset_main_account_closes_the_old_one_and_cancels_its_orders(db):
    coins = seed_crypto(db)
    user = make_user(db)
    old = one(db, "CALL open_main_account(%s)", user)["p_session_id"]
    db.execute("INSERT INTO trade_order (portfolio_id, asset_id, side, quantity, placed_at_sim) "
               "SELECT p.id, %s, 'buy', 1, s.sim_time FROM portfolio p JOIN sim_session s ON s.id = p.session_id "
               "WHERE s.id = %s", (coins["BTC"], old))
    new = one(db, "CALL reset_main_account(%s, 5000)", user)["p_session_id"]
    assert new != old
    assert one(db, "SELECT status FROM sim_session WHERE id = %s", old)["status"] == "finished"
    assert one(db, "SELECT o.status FROM trade_order o JOIN portfolio p ON p.id = o.portfolio_id "
                   "WHERE p.session_id = %s", old)["status"] == "cancelled"
    assert one(db, "SELECT cash FROM portfolio WHERE session_id = %s", new)["cash"] == 5000
