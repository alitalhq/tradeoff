-- UPDATE: Mehmet 4. dönem için alış sınırını 4.000'den 5.000 dolara çıkarıyor
UPDATE period_limit pl
SET max_buy_amount = 5000
FROM trading_period tp, portfolio p, app_user u
WHERE tp.id = pl.period_id
  AND p.id = pl.portfolio_id
  AND u.id = p.user_id
  AND u.email = 'mehmet@example.com'
  AND tp.period_no = 4
RETURNING tp.period_no, pl.max_buy_amount, pl.max_orders;
