-- Deniz 500 AVAX almak istiyor: emir "pending" yazılır, nakit henüz değişmez
INSERT INTO trade_order (portfolio_id, asset_id, side, quantity, placed_at_sim)
SELECT p.id, a.id, 'buy', 500, s.sim_time
FROM portfolio p
JOIN sim_session s ON s.id = p.session_id
JOIN asset a       ON a.symbol = 'AVAX'
WHERE p.user_id = 6
RETURNING id, side, quantity, status;

SELECT cash AS nakit FROM portfolio WHERE user_id = 6;
