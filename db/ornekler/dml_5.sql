-- DELETE: haber siliniyor; news_asset satırları ON DELETE CASCADE ile birlikte gidiyor
DELETE FROM news
WHERE source = 'ornek' AND external_id = 'sunum-1'
RETURNING id, headline;

SELECT count(*) AS kalan_baglanti
FROM news_asset na JOIN news n ON n.id = na.news_id
WHERE n.source = 'ornek';
