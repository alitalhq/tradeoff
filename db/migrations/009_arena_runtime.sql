-- Arena runtime: decision bookkeeping, equity history and the standings view.

-- One decision per competitor per instant makes a round safe to resume after a restart.
ALTER TABLE agent_decision
    ADD COLUMN error text,
    ADD CONSTRAINT agent_decision_one_per_instant UNIQUE (competitor_id, sim_time);

-- Set after repeated failures; a disabled competitor holds for the rest of the competition.
ALTER TABLE competitor ADD COLUMN disabled_at_sim timestamptz;

CREATE TABLE competitor_equity (
    competitor_id bigint        NOT NULL REFERENCES competitor (id) ON DELETE CASCADE,
    sim_time      timestamptz   NOT NULL,
    equity        numeric(16,2) NOT NULL CHECK (equity >= 0),
    PRIMARY KEY (competitor_id, sim_time)
);

-- Snapshots are taken at the session clock, never back- or forward-dated.
CREATE FUNCTION equity_time_check() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.sim_time IS DISTINCT FROM (
        SELECT s.sim_time FROM competitor c
        JOIN portfolio p ON p.id = c.portfolio_id
        JOIN sim_session s ON s.id = p.session_id
        WHERE c.id = NEW.competitor_id
    ) THEN
        RAISE EXCEPTION 'equity_time_mismatch' USING ERRCODE = 'P0001';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_equity_time_check
    BEFORE INSERT OR UPDATE ON competitor_equity
    FOR EACH ROW EXECUTE FUNCTION equity_time_check();

-- competition_asset repeats the session's asset set (it adds the mask). The duplication is kept
-- consistent here: a competition can only mask assets its session actually trades.
CREATE FUNCTION competition_asset_in_session() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM competition c
        JOIN session_asset sa ON sa.session_id = c.session_id AND sa.asset_id = NEW.asset_id
        WHERE c.id = NEW.competition_id
    ) THEN
        RAISE EXCEPTION 'competition_asset_not_in_session' USING ERRCODE = 'P0001';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_competition_asset_in_session
    BEFORE INSERT OR UPDATE ON competition_asset
    FOR EACH ROW EXECUTE FUNCTION competition_asset_in_session();

-- Leaderboard: latest equity, return against initial cash, worst peak-to-trough drop, filled trades.
CREATE VIEW competition_standing AS
WITH curve AS (
    SELECT e.competitor_id, e.sim_time, e.equity,
           max(e.equity) OVER (PARTITION BY e.competitor_id ORDER BY e.sim_time) AS peak,
           row_number() OVER (PARTITION BY e.competitor_id ORDER BY e.sim_time DESC) AS recency
    FROM competitor_equity e
),
summary AS (
    SELECT competitor_id,
           max(equity) FILTER (WHERE recency = 1) AS equity,
           max(CASE WHEN peak > 0 THEN 1 - equity / peak ELSE 0 END) AS drawdown
    FROM curve
    GROUP BY competitor_id
)
SELECT c.competition_id,
       c.id AS competitor_id,
       c.agent_id,
       coalesce(a.owner_user_id, p.user_id) AS owner_user_id,
       coalesce(s.equity, ses.initial_cash) AS equity,
       round((coalesce(s.equity, ses.initial_cash) / ses.initial_cash - 1) * 100, 2) AS return_pct,
       round(coalesce(s.drawdown, 0) * 100, 2) AS max_drawdown_pct,
       (SELECT count(*) FROM trade_order o WHERE o.portfolio_id = c.portfolio_id AND o.status = 'filled')
           AS trade_count,
       comp.contaminated,
       c.disabled_at_sim
FROM competitor c
JOIN competition comp ON comp.id = c.competition_id
JOIN portfolio p ON p.id = c.portfolio_id
JOIN sim_session ses ON ses.id = comp.session_id
LEFT JOIN agent a ON a.id = c.agent_id
LEFT JOIN summary s ON s.competitor_id = c.id;
