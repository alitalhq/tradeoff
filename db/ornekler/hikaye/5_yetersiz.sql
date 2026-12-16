-- Deniz 5.000 AVAX istiyor, parası yetmiyor: işlem geri alınır, emir reddedilir
INSERT INTO trade_order (portfolio_id, asset_id, side, quantity, placed_at_sim)
SELECT p.id, a.id, 'buy', 5000, s.sim_time
FROM portfolio p JOIN sim_session s ON s.id = p.session_id JOIN asset a ON a.symbol = 'AVAX'
WHERE p.user_id = 6;

BEGIN;
INSERT INTO fill (order_id, filled_at_sim, price, quantity)
SELECT max(id), (SELECT sim_time FROM sim_session WHERE owner_user_id = 6), 6.00, 5000 FROM trade_order;
ROLLBACK;

UPDATE trade_order SET status = 'rejected', reject_reason = 'insufficient_cash'
WHERE id = (SELECT max(id) FROM trade_order)
RETURNING side, quantity, status, reject_reason;

SELECT cash AS nakit FROM portfolio WHERE user_id = 6;
