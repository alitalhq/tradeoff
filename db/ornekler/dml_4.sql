-- INSERT: bir haber ve onun ilgili olduğu iki hisse tek ifadede ekleniyor (çoktan çoğa ilişki)
WITH haber AS (
    INSERT INTO news (source, external_id, headline, url, published_at)
    VALUES ('ornek', 'sunum-1', 'Alfa ve Beta ortak ürün geliştirecek',
            'https://example.com/sunum-1', '2025-06-17 12:00+00')
    RETURNING id
)
INSERT INTO news_asset (news_id, asset_id)
SELECT haber.id, a.id FROM haber CROSS JOIN asset a
WHERE a.symbol IN ('ALFA', 'BETA')
RETURNING news_id, asset_id;
