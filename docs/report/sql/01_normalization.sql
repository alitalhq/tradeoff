-- =====================================================================================
-- Tradeoff · Normalizasyon örnekleri (Ara Rapor 1, Soru 1d)
--
-- Normalizasyon öncesi ("ham") tabloları ayrı bir şemada kurar, örnek kayıtlarla doldurur,
-- güncelleme / ekleme / silme anomalilerini gösterir, tabloları ayrıştırır ve ayrıştırmanın
-- kayıpsız olduğunu doğrular. Projenin asıl tablolarına dokunmaz.
--
-- Çalıştırma:  psql -v ON_ERROR_STOP=1 -d tradeoff -f docs/report/sql/01_normalization.sql
-- Script tekrar çalıştırılabilir: normalization_demo şemasını baştan kurar.
-- Bir doğrulama başarısız olursa RAISE EXCEPTION ile durur; testi bu sayede bozulmayı yakalar.
-- =====================================================================================

DROP SCHEMA IF EXISTS normalization_demo CASCADE;
CREATE SCHEMA normalization_demo;
SET search_path TO normalization_demo;

-- -------------------------------------------------------------------------------------
-- Örnek 1 · HaberHam: bir hücrede birden fazla varlık (1NF ihlali)
--   news_id → headline, asset_ids     asset_ids atomik değil
-- -------------------------------------------------------------------------------------
CREATE TABLE haber_ham (
    news_id   integer PRIMARY KEY,
    headline  text    NOT NULL,
    asset_ids text    NOT NULL          -- "1, 2" gibi virgülle ayrılmış liste
);
INSERT INTO haber_ham VALUES
    (1, 'Teknoloji sektöründe hareketlilik', '1, 2'),
    (2, 'Alfa yeni ürününü duyurdu',          '1');

-- Varlık tablosu (örnek 2 ve 3'teki ayrıştırmanın sonucu) yabancı anahtar hedefi olarak lazım.
CREATE TABLE asset_ref (id integer PRIMARY KEY, symbol text NOT NULL UNIQUE);
INSERT INTO asset_ref VALUES (1, 'ALFA'), (2, 'BETA');

-- Anomali: listede var olmayan bir varlık (99) yazılabiliyor; yabancı anahtar kontrolü yok.
INSERT INTO haber_ham VALUES (3, 'Hatalı bağlantılı haber', '1, 99');
SELECT 'haber_ham: var olmayan varlığa bağlı haber' AS anomali, news_id, asset_ids
FROM haber_ham
WHERE EXISTS (
    SELECT 1 FROM unnest(string_to_array(asset_ids, ',')) AS x(id)
    WHERE trim(x.id)::int NOT IN (SELECT id FROM asset_ref)
);
-- Anomali: BETA bağlantısını silmek için metnin içini düzenlemek gerekiyor.
SELECT 'haber_ham: BETA bağlantısını silmek metin düzenlemesi ister' AS anomali, news_id,
       asset_ids AS once, regexp_replace(asset_ids, '(^|,\s*)2(?=,|$)', '') AS sonra
FROM haber_ham WHERE news_id = 1;
DELETE FROM haber_ham WHERE news_id = 3;

-- Ayrıştırma: news(id, headline) + news_asset(news_id, asset_id)
CREATE TABLE news (
    id       integer PRIMARY KEY,
    headline text    NOT NULL
);
CREATE TABLE news_asset (
    news_id  integer REFERENCES news (id),
    asset_id integer REFERENCES asset_ref (id),
    PRIMARY KEY (news_id, asset_id)
);
INSERT INTO news SELECT news_id, headline FROM haber_ham;
INSERT INTO news_asset
SELECT h.news_id, trim(x.id)::int
FROM haber_ham h CROSS JOIN LATERAL unnest(string_to_array(h.asset_ids, ',')) AS x(id);

-- Ayrıştırmadan sonra aynı hata yabancı anahtar tarafından reddedilir.
DO $$
BEGIN
    INSERT INTO normalization_demo.news_asset VALUES (2, 99);
    RAISE EXCEPTION 'beklenmeyen: news_asset var olmayan varlığı kabul etti';
EXCEPTION WHEN foreign_key_violation THEN
    RAISE NOTICE 'news_asset (2, 99) reddedildi: %', SQLERRM;
END $$;

-- -------------------------------------------------------------------------------------
-- Örnek 2 · FiyatHam: varlık adı her fiyat satırında (2NF ihlali)
--   (asset_id, timeframe, bar_start) → open, close      asset_id → symbol, asset_name
-- -------------------------------------------------------------------------------------
CREATE TABLE fiyat_ham (
    asset_id   integer,
    timeframe  text,
    bar_start  timestamptz,
    symbol     text    NOT NULL,
    asset_name text    NOT NULL,
    open       numeric(14,4) NOT NULL,
    close      numeric(14,4) NOT NULL,
    PRIMARY KEY (asset_id, timeframe, bar_start)
);
INSERT INTO fiyat_ham VALUES
    (1, '1h', '2024-01-02 14:00+00', 'ALFA', 'Alfa Teknoloji', 98, 100),
    (1, '1h', '2024-01-02 15:00+00', 'ALFA', 'Alfa Teknoloji', 100, 110),
    (2, '1h', '2024-01-02 14:00+00', 'BETA', 'Beta Yazılım',   49, 50);

-- Ekleme anomalisi: fiyatı henüz olmayan bir varlık eklenemez (anahtar alanları boş kalamaz).
DO $$
BEGIN
    INSERT INTO normalization_demo.fiyat_ham (asset_id, timeframe, bar_start, symbol, asset_name, open, close)
    VALUES (3, NULL, NULL, 'GAMA', 'Gama Enerji', 0, 0);
    RAISE EXCEPTION 'beklenmeyen: fiyatsız varlık eklendi';
EXCEPTION WHEN not_null_violation THEN
    RAISE NOTICE 'fiyat_ham: fiyatı olmayan GAMA eklenemedi: %', SQLERRM;
END $$;

-- Güncelleme anomalisi: ad yalnızca bir satırda değişirse aynı varlığın iki adı olur.
UPDATE fiyat_ham SET asset_name = 'Alfa Teknoloji A.Ş.'
WHERE asset_id = 1 AND bar_start = '2024-01-02 15:00+00';
SELECT 'fiyat_ham: aynı varlığın birden fazla adı' AS anomali, asset_id,
       string_agg(DISTINCT asset_name, ' | ') AS adlar
FROM fiyat_ham GROUP BY asset_id HAVING count(DISTINCT asset_name) > 1;
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM normalization_demo.fiyat_ham GROUP BY asset_id HAVING count(DISTINCT asset_name) > 1) THEN
        RAISE EXCEPTION 'güncelleme anomalisi gösterilemedi';
    END IF;
END $$;
UPDATE fiyat_ham SET asset_name = 'Alfa Teknoloji' WHERE asset_id = 1;

-- Silme anomalisi: BETA'nın tek fiyat satırı silinince varlığın adı da kaybolur.
CREATE TEMP TABLE beta_satir AS SELECT * FROM fiyat_ham WHERE asset_id = 2;
DELETE FROM fiyat_ham WHERE asset_id = 2;
SELECT 'fiyat_ham: son fiyat silinince BETA adı kayboldu' AS anomali,
       count(*) FILTER (WHERE symbol = 'BETA') AS beta_kalan_satir
FROM fiyat_ham;
INSERT INTO fiyat_ham SELECT * FROM beta_satir;
DROP TABLE beta_satir;

-- Ayrıştırma: asset(id, symbol, name) + price_bar(asset_id, timeframe, bar_start, open, close)
CREATE TABLE asset (
    id     integer PRIMARY KEY,
    symbol text    NOT NULL UNIQUE,
    name   text    NOT NULL
);
CREATE TABLE price_bar (
    asset_id  integer REFERENCES asset (id),
    timeframe text,
    bar_start timestamptz,
    open      numeric(14,4) NOT NULL,
    close     numeric(14,4) NOT NULL,
    PRIMARY KEY (asset_id, timeframe, bar_start)
);
INSERT INTO asset SELECT DISTINCT asset_id, symbol, asset_name FROM fiyat_ham;
INSERT INTO price_bar SELECT asset_id, timeframe, bar_start, open, close FROM fiyat_ham;
-- Artık fiyatsız varlık eklenebilir.
INSERT INTO asset VALUES (3, 'GAMA', 'Gama Enerji');

-- -------------------------------------------------------------------------------------
-- Örnek 3 · VarlikHam: sektör ve borsa bilgisinin tekrarı (3NF ihlali, geçişli bağımlılık)
--   asset_id → sector_id → sector_name      asset_id → exchange_id → exchange_code, name, timezone
-- -------------------------------------------------------------------------------------
CREATE TABLE varlik_ham (
    asset_id      integer PRIMARY KEY,
    symbol        text NOT NULL UNIQUE,
    name          text NOT NULL,
    sector_id     integer NOT NULL,
    sector_name   text NOT NULL,
    exchange_id   integer NOT NULL,
    exchange_code text NOT NULL,
    exchange_name text NOT NULL,
    timezone      text NOT NULL
);
INSERT INTO varlik_ham VALUES
    (1, 'ALFA', 'Alfa Teknoloji', 1, 'Teknoloji', 1, 'NASDAQ', 'Nasdaq Stock Market', 'America/New_York'),
    (2, 'BETA', 'Beta Yazılım',   1, 'Teknoloji', 1, 'NASDAQ', 'Nasdaq Stock Market', 'America/New_York');

-- Güncelleme anomalisi: saat dilimi tek satırda düzeltilirse aynı borsanın iki saat dilimi olur.
UPDATE varlik_ham SET timezone = 'US/Eastern' WHERE asset_id = 1;
SELECT 'varlik_ham: aynı borsanın birden fazla saat dilimi' AS anomali, exchange_id,
       string_agg(DISTINCT timezone, ' | ') AS saat_dilimleri
FROM varlik_ham GROUP BY exchange_id HAVING count(DISTINCT timezone) > 1;
UPDATE varlik_ham SET timezone = 'America/New_York';

-- Ekleme anomalisi: varlığı olmayan "Finans" sektörü bu tabloda tutulamaz.
DO $$
BEGIN
    INSERT INTO normalization_demo.varlik_ham (sector_id, sector_name) VALUES (2, 'Finans');
    RAISE EXCEPTION 'beklenmeyen: varlıksız sektör eklendi';
EXCEPTION WHEN not_null_violation THEN
    RAISE NOTICE 'varlik_ham: varlığı olmayan sektör eklenemedi: %', SQLERRM;
END $$;

-- Ayrıştırma: sector(id, name) + exchange(id, code, name, timezone) + asset_x(id, symbol, name, sector_id, exchange_id)
CREATE TABLE sector (id integer PRIMARY KEY, name text NOT NULL UNIQUE);
CREATE TABLE exchange (id integer PRIMARY KEY, code text NOT NULL UNIQUE, name text NOT NULL, timezone text NOT NULL);
CREATE TABLE asset_x (
    id          integer PRIMARY KEY,
    symbol      text    NOT NULL UNIQUE,
    name        text    NOT NULL,
    sector_id   integer NOT NULL REFERENCES sector (id),
    exchange_id integer NOT NULL REFERENCES exchange (id)
);
INSERT INTO sector SELECT DISTINCT sector_id, sector_name FROM varlik_ham;
INSERT INTO exchange SELECT DISTINCT exchange_id, exchange_code, exchange_name, timezone FROM varlik_ham;
INSERT INTO asset_x SELECT asset_id, symbol, name, sector_id, exchange_id FROM varlik_ham;
INSERT INTO sector VALUES (2, 'Finans');            -- artık varlıksız sektör tutulabilir
INSERT INTO exchange VALUES (2, 'NYSE', 'New York Stock Exchange', 'America/New_York');

-- -------------------------------------------------------------------------------------
-- Örnek 4 · ModelHam: sağlayıcı adının tekrarı (2NF ihlali, aday anahtar (provider_id, model_code))
--   provider_id → provider_name
-- -------------------------------------------------------------------------------------
CREATE TABLE model_ham (
    model_id         integer PRIMARY KEY,
    provider_id      integer NOT NULL,
    provider_name    text    NOT NULL,
    model_code       text    NOT NULL,
    knowledge_cutoff date    NOT NULL,
    UNIQUE (provider_id, model_code)
);
INSERT INTO model_ham VALUES
    (1, 2, 'OpenAI',    'ornek-model-a', '2023-01-01'),
    (2, 1, 'Anthropic', 'ornek-model-b', '2025-01-01'),
    (3, 2, 'OpenAI',    'ornek-model-c', '2023-06-01');

UPDATE model_ham SET provider_name = 'Open AI' WHERE model_id = 3;
SELECT 'model_ham: aynı sağlayıcının iki adı' AS anomali, provider_id,
       string_agg(DISTINCT provider_name, ' | ') AS adlar
FROM model_ham GROUP BY provider_id HAVING count(DISTINCT provider_name) > 1;
UPDATE model_ham SET provider_name = 'OpenAI' WHERE provider_id = 2;

-- Ayrıştırma: llm_provider(id, name) + llm_model(id, provider_id, model_code, knowledge_cutoff)
CREATE TABLE llm_provider (id integer PRIMARY KEY, name text NOT NULL UNIQUE);
CREATE TABLE llm_model (
    id               integer PRIMARY KEY,
    provider_id      integer NOT NULL REFERENCES llm_provider (id),
    model_code       text    NOT NULL,
    knowledge_cutoff date    NOT NULL,
    UNIQUE (provider_id, model_code)
);
INSERT INTO llm_provider SELECT DISTINCT provider_id, provider_name FROM model_ham;
INSERT INTO llm_provider VALUES (3, 'Google');      -- modeli olmayan sağlayıcı
INSERT INTO llm_model SELECT model_id, provider_id, model_code, knowledge_cutoff FROM model_ham;

-- -------------------------------------------------------------------------------------
-- Örnek 5 · AjanKatilim: 3NF ama BCNF değil
--   agent_id → owner_user_id      (competition_id, owner_user_id) → agent_id
--   Aday anahtarlar: (competition_id, owner_user_id), (competition_id, agent_id)
-- -------------------------------------------------------------------------------------
CREATE TABLE ajan_katilim (
    competition_id integer,
    owner_user_id  integer,
    agent_id       integer NOT NULL,
    PRIMARY KEY (competition_id, owner_user_id),
    UNIQUE (competition_id, agent_id)
);
INSERT INTO ajan_katilim VALUES (1, 1, 1), (2, 1, 1), (3, 1, 3), (1, 2, 2);

-- Güncelleme anomalisi: ajanın sahibi yalnızca bir satırda değişirse ajanın iki sahibi olur.
UPDATE ajan_katilim SET owner_user_id = 2 WHERE competition_id = 2 AND agent_id = 1;
SELECT 'ajan_katilim: aynı ajanın iki sahibi' AS anomali, agent_id,
       string_agg(DISTINCT owner_user_id::text, ' | ') AS sahipler
FROM ajan_katilim GROUP BY agent_id HAVING count(DISTINCT owner_user_id) > 1;
UPDATE ajan_katilim SET owner_user_id = 1 WHERE agent_id = 1;

-- Ayrıştırma: ajan_sahibi(agent_id, owner_user_id) + yarisma_ajani(competition_id, agent_id)
CREATE TABLE ajan_sahibi (agent_id integer PRIMARY KEY, owner_user_id integer NOT NULL);
CREATE TABLE yarisma_ajani (
    competition_id integer,
    agent_id       integer REFERENCES ajan_sahibi (agent_id),
    PRIMARY KEY (competition_id, agent_id)
);
INSERT INTO ajan_sahibi SELECT DISTINCT agent_id, owner_user_id FROM ajan_katilim;
INSERT INTO yarisma_ajani SELECT competition_id, agent_id FROM ajan_katilim;

-- Kayıplı ayrıştırma karşılaştırması: (competition_id, owner_user_id) + (owner_user_id, agent_id)
-- ortak alan owner_user_id hiçbir tarafta anahtar değildir; birleştirme sahte satırlar üretir.
SELECT 'kayıplı ayrıştırma: sahte satır' AS uyari, sahte.*
FROM (
    SELECT DISTINCT a.competition_id, a.owner_user_id, b.agent_id
    FROM (SELECT DISTINCT competition_id, owner_user_id FROM ajan_katilim) a
    JOIN (SELECT DISTINCT owner_user_id, agent_id FROM ajan_katilim) b USING (owner_user_id)
    EXCEPT
    SELECT competition_id, owner_user_id, agent_id FROM ajan_katilim
) sahte
ORDER BY competition_id, owner_user_id, agent_id;

-- -------------------------------------------------------------------------------------
-- Kayıpsız birleştirme kontrolü: ayrıştırılan tablolar ortak anahtar üzerinden birleşince
-- ham tabloyu fazla ya da eksik satır olmadan geri vermeli (iki yönlü EXCEPT boş).
-- -------------------------------------------------------------------------------------
CREATE VIEW kayipsiz_kontrol AS
WITH haber AS (
    SELECT n.id AS news_id, n.headline, string_agg(na.asset_id::text, ', ' ORDER BY na.asset_id) AS asset_ids
    FROM news n JOIN news_asset na ON na.news_id = n.id GROUP BY n.id, n.headline
), fiyat AS (
    SELECT p.asset_id, p.timeframe, p.bar_start, a.symbol, a.name AS asset_name, p.open, p.close
    FROM price_bar p JOIN asset a ON a.id = p.asset_id
), varlik AS (
    SELECT a.id, a.symbol, a.name, s.id AS sector_id, s.name AS sector_name,
           e.id AS exchange_id, e.code, e.name AS exchange_name, e.timezone
    FROM asset_x a JOIN sector s ON s.id = a.sector_id JOIN exchange e ON e.id = a.exchange_id
), model AS (
    SELECT m.id, p.id AS provider_id, p.name, m.model_code, m.knowledge_cutoff
    FROM llm_model m JOIN llm_provider p ON p.id = m.provider_id
), katilim AS (
    SELECT y.competition_id, s.owner_user_id, y.agent_id
    FROM yarisma_ajani y JOIN ajan_sahibi s USING (agent_id)
)
SELECT 'HaberHam' AS tablo,
       (SELECT count(*) FROM (SELECT * FROM haber EXCEPT SELECT * FROM haber_ham) x)
     + (SELECT count(*) FROM (SELECT * FROM haber_ham EXCEPT SELECT * FROM haber) x) AS fark,
       (SELECT count(*) FROM haber_ham) AS ham_satir
UNION ALL
SELECT 'FiyatHam',
       (SELECT count(*) FROM (SELECT * FROM fiyat EXCEPT SELECT * FROM fiyat_ham) x)
     + (SELECT count(*) FROM (SELECT * FROM fiyat_ham EXCEPT SELECT * FROM fiyat) x),
       (SELECT count(*) FROM fiyat_ham)
UNION ALL
SELECT 'VarlikHam',
       (SELECT count(*) FROM (SELECT * FROM varlik EXCEPT SELECT * FROM varlik_ham) x)
     + (SELECT count(*) FROM (SELECT * FROM varlik_ham EXCEPT SELECT * FROM varlik) x),
       (SELECT count(*) FROM varlik_ham)
UNION ALL
SELECT 'ModelHam',
       (SELECT count(*) FROM (SELECT * FROM model EXCEPT SELECT * FROM model_ham) x)
     + (SELECT count(*) FROM (SELECT * FROM model_ham EXCEPT SELECT * FROM model) x),
       (SELECT count(*) FROM model_ham)
UNION ALL
SELECT 'AjanKatilim',
       (SELECT count(*) FROM (SELECT * FROM katilim EXCEPT SELECT * FROM ajan_katilim) x)
     + (SELECT count(*) FROM (SELECT * FROM ajan_katilim EXCEPT SELECT * FROM katilim) x),
       (SELECT count(*) FROM ajan_katilim);

SELECT * FROM kayipsiz_kontrol;

DO $$
DECLARE bad text;
BEGIN
    SELECT string_agg(tablo, ', ') INTO bad FROM normalization_demo.kayipsiz_kontrol WHERE fark <> 0;
    IF bad IS NOT NULL THEN
        RAISE EXCEPTION 'kayıpsız birleştirme sağlanmadı: %', bad;
    END IF;
END $$;

-- Bağımlılıkların ayrıştırılmış tablolarda korunduğunu gösteren kontrol: her belirleyici
-- artık kendi tablosunun anahtarı, bu yüzden aşağıdaki sorgular boş döner.
SELECT 'ihlal' AS durum, sector_id FROM varlik_ham GROUP BY sector_id HAVING count(DISTINCT sector_name) > 1
UNION ALL
SELECT 'ihlal', exchange_id FROM varlik_ham GROUP BY exchange_id HAVING count(DISTINCT timezone) > 1
UNION ALL
SELECT 'ihlal', provider_id FROM model_ham GROUP BY provider_id HAVING count(DISTINCT provider_name) > 1
UNION ALL
SELECT 'ihlal', agent_id FROM ajan_katilim GROUP BY agent_id HAVING count(DISTINCT owner_user_id) > 1;

RESET search_path;
