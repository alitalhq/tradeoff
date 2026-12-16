-- Alış: emir, saat ve gerçekleşme tek transaction; nakit ve emir durumunu tetikleyici günceller
BEGIN;

INSERT INTO trade_order (portfolio_id, asset_id, side, quantity, placed_at_sim)
SELECT p.id, a.id, 'buy', 20, s.sim_time
FROM app_user u
JOIN sim_session s ON s.owner_user_id = u.id AND s.mode = 'replay'
JOIN portfolio p   ON p.session_id = s.id AND p.user_id = u.id
JOIN asset a       ON a.symbol = 'GAMA'
WHERE u.email = 'ayse@example.com';

UPDATE sim_session s SET sim_time = '2025-06-17 20:00+00'
FROM app_user u
WHERE u.id = s.owner_user_id AND u.email = 'ayse@example.com' AND s.mode = 'replay';

INSERT INTO fill (order_id, filled_at_sim, price, quantity)
SELECT o.id, b.bar_start, b.open, o.quantity
FROM trade_order o
JOIN price_bar b ON b.asset_id = o.asset_id AND b.timeframe = '1d'
                AND b.bar_start >= o.placed_at_sim
WHERE o.id = (SELECT max(id) FROM trade_order)
ORDER BY b.bar_start LIMIT 1;

COMMIT;

SELECT o.id AS emir, o.status AS durum, f.price AS fiyat,
       o.quantity AS miktar, p.cash AS kalan_nakit
FROM trade_order o
JOIN fill f      ON f.order_id = o.id
JOIN portfolio p ON p.id = o.portfolio_id
WHERE o.id = (SELECT max(id) FROM trade_order);
