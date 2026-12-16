-- Opening and restarting a main account is several writes that must succeed or fail together. They
-- live in procedures so the API, the seed script and a person in psql all follow the same steps.

-- Returns the user's open main account in p_session_id, creating it if there is none.
CREATE PROCEDURE open_main_account(
    p_user_id          bigint,
    p_cash             numeric     DEFAULT 10000,
    p_now              timestamptz DEFAULT clock_timestamp(),
    INOUT p_session_id bigint      DEFAULT NULL
)
LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO sim_session (owner_user_id, mode, bar_timeframe, start_at, sim_time, status, initial_cash, is_main)
    VALUES (p_user_id, 'live', '1m', p_now, p_now, 'running', p_cash, true)
    ON CONFLICT (owner_user_id) WHERE is_main AND status <> 'finished' DO NOTHING
    RETURNING id INTO p_session_id;

    IF p_session_id IS NULL THEN
        -- Already open, possibly by a concurrent call.
        SELECT id INTO p_session_id FROM sim_session
        WHERE owner_user_id = p_user_id AND is_main AND status <> 'finished';
        RETURN;
    END IF;

    INSERT INTO portfolio (session_id, user_id) VALUES (p_session_id, p_user_id);
    INSERT INTO session_asset (session_id, asset_id)
    SELECT p_session_id, a.id
    FROM asset a JOIN exchange e ON e.id = a.exchange_id
    WHERE e.code = 'BINANCE' AND a.is_active;
END;
$$;

-- Closes the open main account (kept for the record, pending orders cancelled) and opens a new one.
CREATE PROCEDURE reset_main_account(
    p_user_id          bigint,
    p_cash             numeric     DEFAULT 10000,
    p_now              timestamptz DEFAULT clock_timestamp(),
    INOUT p_session_id bigint      DEFAULT NULL
)
LANGUAGE plpgsql AS $$
DECLARE
    old_id bigint;
BEGIN
    SELECT id INTO old_id FROM sim_session
    WHERE owner_user_id = p_user_id AND is_main AND status <> 'finished'
    FOR UPDATE;

    IF old_id IS NOT NULL THEN
        UPDATE sim_session
        SET sim_time = greatest(p_now, sim_time),
            end_at   = greatest(p_now, sim_time, start_at + interval '1 second'),
            status   = 'finished'
        WHERE id = old_id;
        UPDATE trade_order SET status = 'cancelled'
        WHERE status = 'pending' AND portfolio_id IN (SELECT id FROM portfolio WHERE session_id = old_id);
    END IF;

    p_session_id := NULL;
    CALL open_main_account(p_user_id, p_cash, p_now, p_session_id);
END;
$$;
