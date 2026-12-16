-- Parası yetmeyen alış: son adım hata verince transaction'ın tamamı geri alınır
SELECT p.cash AS once_nakit, (SELECT count(*) FROM trade_order) AS once_emir_sayisi
FROM portfolio p
JOIN sim_session s ON s.id = p.session_id
JOIN app_user u    ON u.id = p.user_id
WHERE u.email = 'ayse@example.com' AND s.mode = 'replay';

BEGIN;

INSERT INTO trade_order (portfolio_id, asset_id, side, quantity, placed_at_sim)
SELECT p.id, a.id, 'buy', 5000, s.sim_time
FROM app_user u
JOIN sim_session s ON s.owner_user_id = u.id AND s.mode = 'replay'
JOIN portfolio p   ON p.session_id = s.id AND p.user_id = u.id
JOIN asset a       ON a.symbol = 'GAMA'
WHERE u.email = 'ayse@example.com';

INSERT INTO fill (order_id, filled_at_sim, price, quantity)
SELECT o.id, o.placed_at_sim, 55.00, o.quantity
FROM trade_order o WHERE o.id = (SELECT max(id) FROM trade_order);

COMMIT;

SELECT p.cash AS sonra_nakit, (SELECT count(*) FROM trade_order) AS sonra_emir_sayisi
FROM portfolio p
JOIN sim_session s ON s.id = p.session_id
JOIN app_user u    ON u.id = p.user_id
WHERE u.email = 'ayse@example.com' AND s.mode = 'replay';
