-- Report card: one rule review and at most one LLM comment per closed trade, the session's equity
-- curve and scorecard, and the LLM's overall comment. Everything is bounded by the session clock.

-- A closing fill is reviewed once per kind; regenerating a review updates it in place.
CREATE UNIQUE INDEX trade_review_one_per_close ON trade_review (close_fill_id, review_type);

-- The LLM's overall comment on a portfolio, kept as a history. as_of_sim records what the model could
-- know: nothing after the session clock at the moment it was asked.
CREATE TABLE report_comment (
    id                bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    portfolio_id      bigint      NOT NULL REFERENCES portfolio (id) ON DELETE CASCADE,
    model_id          bigint      NOT NULL REFERENCES llm_model (id),
    as_of_sim         timestamptz NOT NULL,
    body              text        NOT NULL CHECK (length(body) > 0),
    prompt_tokens     integer     CHECK (prompt_tokens >= 0),
    completion_tokens integer     CHECK (completion_tokens >= 0),
    created_at        timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX report_comment_portfolio_idx ON report_comment (portfolio_id, created_at DESC);

CREATE FUNCTION report_comment_time_check() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.as_of_sim IS DISTINCT FROM (
        SELECT s.sim_time FROM portfolio p JOIN sim_session s ON s.id = p.session_id WHERE p.id = NEW.portfolio_id
    ) THEN
        RAISE EXCEPTION 'comment_time_mismatch' USING ERRCODE = 'P0001';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_report_comment_time_check
    BEFORE INSERT OR UPDATE ON report_comment
    FOR EACH ROW EXECUTE FUNCTION report_comment_time_check();

-- Equity (cash + holdings at the last visible close) at the session start, at every visible bar close
-- of an asset the portfolio has traded, and at the session clock. Cash is rebuilt from the fill ledger
-- with the same cent rounding as trg_fill_apply, plus dividends; holdings from fills plus splits.
CREATE FUNCTION portfolio_equity_curve(p_portfolio_id bigint)
RETURNS TABLE (at timestamptz, equity numeric)
LANGUAGE sql STABLE AS $$
    WITH ctx AS (
        SELECT s.id AS session_id, s.initial_cash, s.start_at, s.sim_time, s.bar_timeframe
        FROM portfolio p JOIN sim_session s ON s.id = p.session_id
        WHERE p.id = p_portfolio_id
    ),
    cash_event AS (
        SELECT f.filled_at_sim AS at,
               CASE WHEN o.side = 'buy' THEN -(ceil(f.price * f.quantity * 100) / 100 + f.fee)
                    ELSE floor(f.price * f.quantity * 100) / 100 - f.fee END AS delta
        FROM fill f JOIN trade_order o ON o.id = f.order_id
        WHERE o.portfolio_id = p_portfolio_id
        UNION ALL
        SELECT ap.applied_at_sim, ap.cash_delta
        FROM corporate_action_applied ap
        WHERE ap.portfolio_id = p_portfolio_id AND ap.cash_delta <> 0
    ),
    qty_event AS (
        SELECT o.asset_id, f.filled_at_sim AS at,
               CASE WHEN o.side = 'buy' THEN f.quantity ELSE -f.quantity END AS qty
        FROM fill f JOIN trade_order o ON o.id = f.order_id
        WHERE o.portfolio_id = p_portfolio_id
        UNION ALL
        SELECT ca.asset_id, ap.applied_at_sim, ap.qty_delta
        FROM corporate_action_applied ap JOIN corporate_action ca ON ca.id = ap.corporate_action_id
        WHERE ap.portfolio_id = p_portfolio_id AND ca.action_type = 'split'
    ),
    point AS (
        SELECT DISTINCT b.bar_end AS at
        FROM ctx JOIN price_bar b ON b.timeframe = ctx.bar_timeframe
        WHERE b.asset_id IN (SELECT DISTINCT asset_id FROM qty_event)
          AND b.bar_end > ctx.start_at AND b.bar_end <= ctx.sim_time
        UNION SELECT start_at FROM ctx
        UNION SELECT sim_time FROM ctx
    )
    SELECT pt.at,
           round(ctx.initial_cash
                 + coalesce((SELECT sum(c.delta) FROM cash_event c WHERE c.at <= pt.at), 0)
                 + coalesce((
                       SELECT sum(h.qty * coalesce((
                                  SELECT b.close FROM price_bar b
                                  WHERE b.asset_id = h.asset_id AND b.timeframe = ctx.bar_timeframe
                                    AND b.bar_end <= pt.at
                                  ORDER BY b.bar_start DESC LIMIT 1), 0))
                       FROM (SELECT q.asset_id, sum(q.qty) AS qty FROM qty_event q
                             WHERE q.at <= pt.at GROUP BY q.asset_id) h), 0), 2)
    FROM point pt CROSS JOIN ctx
    ORDER BY pt.at
$$;

-- One row of headline numbers for a portfolio. Realized results come from the rule reviews, so the
-- caller refreshes those first; everything else is read straight from the ledger.
CREATE FUNCTION portfolio_scorecard(p_portfolio_id bigint)
RETURNS TABLE (
    initial_cash     numeric,
    cash             numeric,
    market_value     numeric,
    equity           numeric,
    return_pct       numeric,
    realized_pnl     numeric,
    dividends        numeric,
    closed_trades    bigint,
    wins             bigint,
    losses           bigint,
    win_rate_pct     numeric,
    avg_win          numeric,
    avg_loss         numeric,
    profit_factor    numeric,
    max_drawdown_pct numeric,
    orders_placed    bigint,
    orders_filled    bigint,
    orders_rejected  bigint,
    fees             numeric
)
LANGUAGE sql STABLE AS $$
    WITH ctx AS (
        SELECT p.id, p.cash, s.id AS session_id, s.initial_cash
        FROM portfolio p JOIN sim_session s ON s.id = p.session_id
        WHERE p.id = p_portfolio_id
    ),
    mv AS (
        SELECT coalesce(sum(pos.net_qty * coalesce(latest_price_as_of(ctx.session_id, pos.asset_id), 0)), 0) AS value
        FROM ctx LEFT JOIN position pos ON pos.portfolio_id = ctx.id
    ),
    rv AS (
        SELECT count(*) AS n,
               count(*) FILTER (WHERE pnl > 0) AS wins,
               count(*) FILTER (WHERE pnl < 0) AS losses,
               coalesce(sum(pnl), 0) AS total,
               avg(pnl) FILTER (WHERE pnl > 0) AS avg_win,
               avg(pnl) FILTER (WHERE pnl < 0) AS avg_loss,
               sum(pnl) FILTER (WHERE pnl > 0) AS gross_win,
               -sum(pnl) FILTER (WHERE pnl < 0) AS gross_loss
        FROM trade_review WHERE portfolio_id = p_portfolio_id AND review_type = 'rule'
    ),
    curve AS (
        SELECT equity, max(equity) OVER (ORDER BY at) AS peak
        FROM portfolio_equity_curve(p_portfolio_id)
    ),
    ord AS (
        SELECT count(*) AS placed,
               count(*) FILTER (WHERE status = 'filled') AS filled,
               count(*) FILTER (WHERE status = 'rejected') AS rejected
        FROM trade_order WHERE portfolio_id = p_portfolio_id
    )
    SELECT ctx.initial_cash,
           ctx.cash,
           round(mv.value, 2),
           round(ctx.cash + mv.value, 2),
           round(((ctx.cash + mv.value) / ctx.initial_cash - 1) * 100, 2),
           round(rv.total, 2),
           (SELECT coalesce(sum(cash_delta), 0) FROM corporate_action_applied WHERE portfolio_id = ctx.id),
           rv.n,
           rv.wins,
           rv.losses,
           CASE WHEN rv.n > 0 THEN round(rv.wins * 100.0 / rv.n, 2) END,
           round(rv.avg_win, 2),
           round(rv.avg_loss, 2),
           CASE WHEN rv.gross_loss > 0 THEN round(coalesce(rv.gross_win, 0) / rv.gross_loss, 2) END,
           (SELECT round(coalesce(max(CASE WHEN peak > 0 THEN 1 - equity / peak ELSE 0 END), 0) * 100, 2) FROM curve),
           ord.placed,
           ord.filled,
           ord.rejected,
           (SELECT coalesce(sum(f.fee), 0) FROM fill f JOIN trade_order o ON o.id = f.order_id
            WHERE o.portfolio_id = ctx.id)
    FROM ctx CROSS JOIN mv CROSS JOIN rv CROSS JOIN ord
$$;
