-- UPDATE: Ayşe bekleyen limit emrinden vazgeçiyor
UPDATE trade_order o
SET status = 'cancelled'
FROM portfolio p
JOIN app_user u ON u.id = p.user_id
WHERE p.id = o.portfolio_id
  AND u.email = 'ayse@example.com'
  AND o.status = 'pending'
RETURNING o.id, o.side, o.quantity, o.limit_price, o.status;
