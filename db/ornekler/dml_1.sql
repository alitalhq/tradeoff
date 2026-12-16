-- INSERT: Ayşe, GAMA için 50 dolardan limit emri veriyor (zaman damgası oturum saatinden alınır)
INSERT INTO trade_order (portfolio_id, asset_id, side, order_type, quantity, limit_price, placed_at_sim)
SELECT p.id, a.id, 'buy', 'limit', 20, 50.00, s.sim_time
FROM app_user u
JOIN sim_session s ON s.owner_user_id = u.id AND s.mode = 'replay'
JOIN portfolio p   ON p.session_id = s.id AND p.user_id = u.id
JOIN asset a       ON a.symbol = 'GAMA'
WHERE u.email = 'ayse@example.com'
RETURNING id, side, quantity, limit_price, status;
