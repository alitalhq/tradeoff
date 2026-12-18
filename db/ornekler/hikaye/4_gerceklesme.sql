-- Yeni fiyat geldi (6,00): emir gerçekleşir, nakdi ve emir durumunu tetikleyici günceller
UPDATE live_quote SET price = 6.00, quoted_at = now()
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
