"""The course report's SQL scripts run against the migrated schema, so they can't drift from it."""
from pathlib import Path

import psycopg
import pytest
from psycopg.rows import dict_row

SQL_DIR = Path(__file__).resolve().parents[2] / "docs" / "report" / "sql"


def script(name: str) -> str:
    # \echo lines are psql output headings; everything else is plain SQL.
    lines = (SQL_DIR / name).read_text().splitlines()
    return "\n".join(line for line in lines if not line.startswith("\\"))


@pytest.fixture
def conn(db_dsn):
    with psycopg.connect(db_dsn, row_factory=dict_row, autocommit=True) as c:
        try:
            yield c
        finally:
            c.execute("DROP SCHEMA IF EXISTS normalization_demo CASCADE")


def test_normalization_script_decomposes_losslessly(conn):
    conn.execute(script("01_normalization.sql"))
    rows = conn.execute("SELECT tablo, fark, ham_satir FROM normalization_demo.kayipsiz_kontrol").fetchall()
    assert {r["tablo"] for r in rows} == {"HaberHam", "FiyatHam", "VarlikHam", "ModelHam", "AjanKatilim"}
    assert all(r["fark"] == 0 and r["ham_satir"] > 0 for r in rows)
    # The script leaves the project's own tables alone.
    assert conn.execute("SELECT count(*) AS n FROM public.asset WHERE symbol IN ('ALFA', 'BETA')").fetchone()["n"] == 0


def test_normalization_script_can_run_twice(conn):
    conn.execute(script("01_normalization.sql"))
    conn.execute(script("01_normalization.sql"))


def test_sample_queries_run_and_leave_no_trace(conn):
    # Every rule in section 4 must reject its bad write, or the script raises.
    conn.execute(script("02_sample_queries.sql"))
    assert conn.execute("SELECT count(*) AS n FROM app_user WHERE email = 'rapor@example.com'").fetchone()["n"] == 0
    assert conn.execute("SELECT count(*) AS n FROM asset WHERE symbol LIKE 'RPR_'").fetchone()["n"] == 0


def test_sample_queries_fail_when_a_rule_is_missing(conn):
    conn.execute("ALTER TABLE fill DISABLE TRIGGER trg_fill_immutable")
    try:
        with pytest.raises(psycopg.errors.RaiseException, match="fill_is_immutable"):
            conn.execute(script("02_sample_queries.sql"))
        conn.execute("ROLLBACK")
    finally:
        conn.execute("ALTER TABLE fill ENABLE TRIGGER trg_fill_immutable")
