-- Fiyat 7,20 oldu, Deniz elindekini satıyor
INSERT INTO trade_order (portfolio_id, asset_id, side, quantity, placed_at_sim)
SELECT p.id, a.id, 'sell', 500, s.sim_time
FROM portfolio p JOIN sim_session s ON s.id = p.session_id JOIN asset a ON a.symbol = 'AVAX'
WHERE p.user_id = 6;

UPDATE live_quote SET price = 7.20, quoted_at = now()
WHERE asset_id = (SELECT id FROM asset WHERE symbol = 'AVAX');

BEGIN;
UPDATE sim_session SET sim_time = now() WHERE owner_user_id = 6;

INSERT INTO fill (order_id, filled_at_sim, price, quantity)
SELECT o.id, now(), q.price, o.quantity
FROM trade_order o
JOIN portfolio p  ON p.id = o.portfolio_id
JOIN live_quote q ON q.asset_id = o.asset_id
WHERE p.user_id = 6 AND o.status = 'pending';
COMMIT;

SELECT o.side, o.status, f.price AS fiyat, f.quantity AS adet, p.cash AS nakit
FROM trade_order o
JOIN fill f      ON f.order_id = o.id
JOIN portfolio p ON p.id = o.portfolio_id
WHERE p.user_id = 6 ORDER BY o.id;
