-- Haber günlerinde fiyat ne kadar oynuyor? 2025'te en az 20 haber günü olan hisseler
SELECT a.symbol                                                   AS hisse,
       count(DISTINCT b.bar_start)                                AS haber_gunu,
       round(avg(abs(b.close / b.open - 1)) * 100, 2)             AS ort_hareket_yuzde,
       round(min(b.close / b.open - 1) * 100, 2)                  AS en_sert_dusus,
       round(max(b.close / b.open - 1) * 100, 2)                  AS en_sert_yukselis
FROM news n
JOIN news_asset na ON na.news_id = n.id
JOIN asset a       ON a.id = na.asset_id
JOIN price_bar b   ON b.asset_id = a.id AND b.timeframe = '1d'
                  AND n.published_at >= b.bar_start AND n.published_at < b.bar_end
WHERE n.published_at >= '2025-01-01'
GROUP BY a.id, a.symbol
HAVING count(DISTINCT b.bar_start) >= 20
ORDER BY ort_hareket_yuzde DESC;
