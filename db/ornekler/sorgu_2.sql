-- Sektörlere göre alış ve satış: alış tutarı 5.000 doları geçen sektörler
SELECT sek.name                                                                     AS sektor,
       count(DISTINCT o.portfolio_id)                                               AS portfoy_sayisi,
       round(sum(f.price * f.quantity) FILTER (WHERE o.side = 'buy'), 2)            AS alis_tutari,
       round(coalesce(sum(f.price * f.quantity) FILTER (WHERE o.side = 'sell'), 0), 2) AS satis_tutari
FROM sector sek
JOIN asset a       ON a.sector_id = sek.id
JOIN trade_order o ON o.asset_id = a.id
JOIN fill f        ON f.order_id = o.id
GROUP BY sek.id, sek.name
HAVING sum(f.price * f.quantity) FILTER (WHERE o.side = 'buy') > 5000
ORDER BY alis_tutari DESC;
