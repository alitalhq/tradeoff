-- Live crypto trading: every user gets one main account, a live session priced by Binance.

INSERT INTO exchange (code, name, timezone) VALUES ('BINANCE', 'Binance', 'UTC')
ON CONFLICT (code) DO NOTHING;
INSERT INTO sector (name) VALUES ('Crypto') ON CONFLICT (name) DO NOTHING;

-- Prices are quoted in USDT (pegged to the dollar); the Binance pair is symbol || 'USDT'. Coins priced
-- under a few cents are left out: price columns keep 4 decimals.
INSERT INTO asset (symbol, name, sector_id, exchange_id)
SELECT v.symbol, v.name, (SELECT id FROM sector WHERE name = 'Crypto'), (SELECT id FROM exchange WHERE code = 'BINANCE')
FROM (VALUES ('BTC', 'Bitcoin'), ('ETH', 'Ethereum'), ('SOL', 'Solana'), ('BNB', 'BNB'),
             ('XRP', 'XRP'), ('AVAX', 'Avalanche')) AS v (symbol, name)
ON CONFLICT (symbol) DO NOTHING;

-- The newest trade price of an asset, replaced about once a second by the feed. Only the latest is
-- kept: history lives in price_bar. A quote counts for a session only once quoted_at <= sim_time.
CREATE TABLE live_quote (
    asset_id  bigint        PRIMARY KEY REFERENCES asset (id),
    price     numeric(14,4) NOT NULL CHECK (price > 0),
    open_24h  numeric(14,4) NOT NULL CHECK (open_24h > 0),
    quoted_at timestamptz   NOT NULL
);

-- A quote never moves back in time; a late, out-of-order message must not overwrite a newer price.
CREATE FUNCTION trg_live_quote_forward() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.quoted_at < OLD.quoted_at THEN
        RETURN NULL;  -- skip the stale update silently
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER live_quote_forward
    BEFORE UPDATE ON live_quote
    FOR EACH ROW EXECUTE FUNCTION trg_live_quote_forward();

-- The user's main account. Old accounts stay for the record after a reset, but only one is open.
ALTER TABLE sim_session ADD COLUMN is_main boolean NOT NULL DEFAULT false;
ALTER TABLE sim_session ADD CONSTRAINT sim_session_main_is_live CHECK (NOT is_main OR mode = 'live');
CREATE UNIQUE INDEX sim_session_one_open_main ON sim_session (owner_user_id)
    WHERE is_main AND status <> 'finished';

-- Live sessions value positions at the latest quote the clock has reached; otherwise the last close.
CREATE OR REPLACE FUNCTION latest_price_as_of(p_session_id bigint, p_asset_id bigint)
RETURNS numeric
LANGUAGE sql STABLE AS $$
    SELECT coalesce(
        (SELECT q.price FROM live_quote q
         WHERE s.mode = 'live' AND q.asset_id = p_asset_id AND q.quoted_at <= s.sim_time),
        (SELECT b.close FROM bars_as_of(s.id, p_asset_id, s.bar_timeframe, 1) b))
    FROM sim_session s
    WHERE s.id = p_session_id
$$;

-- Open main accounts by value: cash plus holdings at each account's latest price.
CREATE VIEW account_leaderboard AS
SELECT s.id AS session_id, s.owner_user_id AS user_id, u.display_name, s.initial_cash,
       p.cash + coalesce((
           SELECT sum(pos.net_qty * coalesce(latest_price_as_of(s.id, pos.asset_id), pos.avg_cost))
           FROM position pos WHERE pos.portfolio_id = p.id), 0) AS equity
FROM sim_session s
JOIN app_user u ON u.id = s.owner_user_id
JOIN portfolio p ON p.session_id = s.id AND p.user_id = s.owner_user_id
WHERE s.is_main AND s.status <> 'finished';
