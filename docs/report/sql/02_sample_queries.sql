-- =====================================================================================
-- Tradeoff · Rapor için örnek sorgular
--
-- Projenin asıl tablolarında küçük bir senaryo kurar (kullanıcı, iki hisse, beş günlük fiyat,
-- haberler, bir geçmişe dönük oturum, alım satımlar ve bir yapay zekâ yarışması), ardından:
--   1. zamana bağlı okuma fonksiyonlarını (bars_as_of, news_as_of, latest_price_as_of),
--   2. birleştirme ve gruplama sorgularını,
--   3. position ve competition_standing görünümlerini, portföy karnesi fonksiyonlarını,
--   4. hatalı veriyi reddeden tetikleyici ve kısıtları
-- çalıştırır. Hepsi tek bir işlem içindedir ve sonda ROLLBACK edilir: veritabanında iz kalmaz.
--
-- Çalıştırma:  psql -v ON_ERROR_STOP=1 -d tradeoff -f docs/report/sql/02_sample_queries.sql
-- Beklenen bir hata oluşmazsa script durur; testi bu sayede kuralların gevşemesini yakalar.
-- =====================================================================================

BEGIN;

-- Kimlikler sıra üreteçlerinden gelir; senaryonun kayıtlarını adlarıyla bulmak için.
CREATE TEMP TABLE rapor_id (ad text PRIMARY KEY, id bigint NOT NULL) ON COMMIT DROP;

-- Beklenen hatayı yakalayıp metnini döndürür; hata oluşmazsa scripti durdurur.
CREATE FUNCTION pg_temp.beklenen_hata(p_sql text, p_beklenen text) RETURNS text
LANGUAGE plpgsql AS $$
DECLARE oldu boolean := false;
BEGIN
    BEGIN
        EXECUTE p_sql;
        oldu := true;
    EXCEPTION WHEN OTHERS THEN
        IF SQLERRM NOT LIKE '%' || p_beklenen || '%' AND SQLSTATE <> p_beklenen THEN
            RAISE EXCEPTION 'beklenen hata "%" yerine: % %', p_beklenen, SQLSTATE, SQLERRM;
        END IF;
        RETURN SQLSTATE || ' · ' || SQLERRM;
    END;
    IF oldu THEN
        RAISE EXCEPTION 'beklenen hata oluşmadı: %', p_beklenen;
    END IF;
    RETURN NULL;
END $$;

CREATE FUNCTION pg_temp.rid(p_ad text) RETURNS bigint LANGUAGE sql AS
$$ SELECT id FROM rapor_id WHERE ad = p_ad $$;

-- -------------------------------------------------------------------------------------
-- Senaryo verisi
-- -------------------------------------------------------------------------------------
WITH u AS (
    INSERT INTO app_user (email, password_hash, display_name) VALUES
        ('rapor@example.com', 'örnek', 'Rapor'), ('rakip@example.com', 'örnek', 'Rakip')
    RETURNING id, display_name
)
INSERT INTO rapor_id SELECT lower(display_name), id FROM u;

WITH s AS (INSERT INTO sector (name) VALUES ('Rapor Teknoloji') RETURNING id),
     e AS (INSERT INTO exchange (code, name, timezone) VALUES ('RPRX', 'Rapor Borsası', 'America/New_York') RETURNING id),
     a AS (
         INSERT INTO asset (symbol, name, sector_id, exchange_id)
         SELECT v.symbol, v.name, s.id, e.id FROM s, e,
                (VALUES ('RPRA', 'Rapor Alfa'), ('RPRB', 'Rapor Beta'), ('RPRC', 'Rapor Gama')) v (symbol, name)
         RETURNING id, symbol
     )
INSERT INTO rapor_id SELECT symbol, id FROM a;

-- Beş işlem günü (3–7 Mart 2025). Günlük çubuk 14:30–21:00 UTC (New York 09:30–16:00).
INSERT INTO price_bar (asset_id, timeframe, bar_start, bar_end, open, high, low, close, volume)
SELECT pg_temp.rid(v.symbol), '1d', (v.day + time '14:30') AT TIME ZONE 'UTC', (v.day + time '21:00') AT TIME ZONE 'UTC',
       v.o, greatest(v.o, v.c) + 1, least(v.o, v.c) - 1, v.c, 1000
FROM (VALUES
    ('RPRA', date '2025-03-03', 100, 102), ('RPRA', date '2025-03-04', 102, 105), ('RPRA', date '2025-03-05', 106, 108),
    ('RPRA', date '2025-03-06', 108, 104), ('RPRA', date '2025-03-07', 104, 110),
    ('RPRB', date '2025-03-03',  50,  51), ('RPRB', date '2025-03-04',  51,  50), ('RPRB', date '2025-03-05',  50,  49),
    ('RPRB', date '2025-03-06',  49,  50), ('RPRB', date '2025-03-07',  50,  52)
) v (symbol, day, o, c);

WITH n AS (
    INSERT INTO news (source, external_id, headline, summary, url, published_at) VALUES
        ('rapor', 'r1', 'Rapor Alfa yeni ürününü duyurdu', 'Ürün ilk çeyrekte satışa çıkacak.', 'https://example.com/r1', '2025-03-04 12:00+00'),
        ('rapor', 'r2', 'Sektörde hareketlilik',          '',                                 'https://example.com/r2', '2025-03-05 13:00+00'),
        ('rapor', 'r3', 'Rapor Beta zarar açıkladı',       'Zarar beklentinin üzerinde.',      'https://example.com/r3', '2025-03-06 12:00+00')
    RETURNING id, external_id
)
INSERT INTO rapor_id SELECT external_id, id FROM n;
INSERT INTO news_asset (news_id, asset_id) VALUES
    (pg_temp.rid('r1'), pg_temp.rid('RPRA')),
    (pg_temp.rid('r2'), pg_temp.rid('RPRA')), (pg_temp.rid('r2'), pg_temp.rid('RPRB')),
    (pg_temp.rid('r3'), pg_temp.rid('RPRB'));

-- Geçmişe dönük oturum: saat 4 Mart kapanışında, bir dönem ve dönem limitleri.
WITH s AS (
    INSERT INTO sim_session (owner_user_id, mode, bar_timeframe, start_at, end_at, sim_time, status, initial_cash, period_length_days)
    VALUES (pg_temp.rid('rapor'), 'replay', '1d', '2025-03-03 05:00+00', '2025-03-10 05:00+00', '2025-03-04 21:00+00',
            'paused', 10000, 7)
    RETURNING id
)
INSERT INTO rapor_id SELECT 'oturum', id FROM s;
INSERT INTO session_asset VALUES (pg_temp.rid('oturum'), pg_temp.rid('RPRA')), (pg_temp.rid('oturum'), pg_temp.rid('RPRB'));
WITH tp AS (
    INSERT INTO trading_period (session_id, period_no, starts_at, ends_at)
    VALUES (pg_temp.rid('oturum'), 1, '2025-03-03 05:00+00', '2025-03-10 05:00+00') RETURNING id
)
INSERT INTO rapor_id SELECT 'donem', id FROM tp;
-- cash verilmez: trg_portfolio_default_cash oturumun başlangıç parasını yazar.
WITH p AS (INSERT INTO portfolio (session_id, user_id) VALUES (pg_temp.rid('oturum'), pg_temp.rid('rapor')) RETURNING id)
INSERT INTO rapor_id SELECT 'portfoy', id FROM p;
INSERT INTO period_limit (portfolio_id, period_id, max_buy_amount, max_sell_amount, max_orders)
VALUES (pg_temp.rid('portfoy'), pg_temp.rid('donem'), 5000, NULL, 5);

-- -------------------------------------------------------------------------------------
-- 1 · Zamana bağlı okuma: oturum saati 4 Mart 21:00
-- -------------------------------------------------------------------------------------
\echo '--- 1a: tablodaki bütün RPRA çubukları ve oturumun görebildikleri'
SELECT (SELECT count(*) FROM price_bar WHERE asset_id = pg_temp.rid('RPRA')) AS tablodaki_cubuk,
       (SELECT count(*) FROM bars_as_of(pg_temp.rid('oturum'), pg_temp.rid('RPRA'), '1d', 100)) AS gorunen_cubuk;

\echo '--- 1b: bars_as_of: yalnızca kapanışı saatten önce olan çubuklar'
SELECT bar_start, bar_end, open, close FROM bars_as_of(pg_temp.rid('oturum'), pg_temp.rid('RPRA'), '1d', 10);

\echo '--- 1c: news_as_of: saatten sonra yayımlanan haberler görünmez'
SELECT published_at, headline FROM news_as_of(pg_temp.rid('oturum'), NULL, 10);

\echo '--- 1d: latest_price_as_of'
SELECT latest_price_as_of(pg_temp.rid('oturum'), pg_temp.rid('RPRA')) AS rpra_son_fiyat,
       latest_price_as_of(pg_temp.rid('oturum'), pg_temp.rid('RPRB')) AS rprb_son_fiyat;

-- -------------------------------------------------------------------------------------
-- Alım satım: emir oturum saatinde verilir, bir sonraki çubuğun açılışında gerçekleşir.
-- Saati ilerletmek, uygulamadaki "adım" düğmesinin yaptığı güncellemedir.
-- -------------------------------------------------------------------------------------
WITH o AS (
    INSERT INTO trade_order (portfolio_id, asset_id, side, quantity, placed_at_sim)
    VALUES (pg_temp.rid('portfoy'), pg_temp.rid('RPRA'), 'buy', 10, '2025-03-04 21:00+00') RETURNING id
)
INSERT INTO rapor_id SELECT 'emir_alis_a', id FROM o;
UPDATE sim_session SET sim_time = '2025-03-05 21:00+00' WHERE id = pg_temp.rid('oturum');
INSERT INTO fill (order_id, filled_at_sim, price, quantity) VALUES (pg_temp.rid('emir_alis_a'), '2025-03-05 14:30+00', 106, 10);

WITH o AS (
    INSERT INTO trade_order (portfolio_id, asset_id, side, quantity, placed_at_sim)
    VALUES (pg_temp.rid('portfoy'), pg_temp.rid('RPRB'), 'buy', 20, '2025-03-05 21:00+00') RETURNING id
)
INSERT INTO rapor_id SELECT 'emir_alis_b', id FROM o;
UPDATE sim_session SET sim_time = '2025-03-06 21:00+00' WHERE id = pg_temp.rid('oturum');
INSERT INTO fill (order_id, filled_at_sim, price, quantity) VALUES (pg_temp.rid('emir_alis_b'), '2025-03-06 14:30+00', 49, 20);

WITH o AS (
    INSERT INTO trade_order (portfolio_id, asset_id, side, quantity, placed_at_sim)
    VALUES (pg_temp.rid('portfoy'), pg_temp.rid('RPRA'), 'sell', 4, '2025-03-06 21:00+00') RETURNING id
)
INSERT INTO rapor_id SELECT 'emir_satis_a', id FROM o;
UPDATE sim_session SET sim_time = '2025-03-07 21:00+00' WHERE id = pg_temp.rid('oturum');
INSERT INTO fill (order_id, filled_at_sim, price, quantity) VALUES (pg_temp.rid('emir_satis_a'), '2025-03-07 14:30+00', 104, 4);

-- -------------------------------------------------------------------------------------
-- 2 · Birleştirme ve gruplama
-- -------------------------------------------------------------------------------------
\echo '--- 2a: emirler, gerçekleşmeler ve hisse adları (INNER/LEFT JOIN)'
SELECT o.id AS emir, a.symbol, o.side, o.quantity, o.status, f.filled_at_sim, f.price,
       round(f.price * f.quantity, 2) AS tutar
FROM trade_order o
JOIN asset a ON a.id = o.asset_id
LEFT JOIN fill f ON f.order_id = o.id
WHERE o.portfolio_id = pg_temp.rid('portfoy')
ORDER BY o.placed_at_sim;

\echo '--- 2b: hisse başına alınan ve satılan miktar (GROUP BY, FILTER)'
SELECT a.symbol,
       count(*)                                                   AS emir_sayisi,
       sum(f.quantity) FILTER (WHERE o.side = 'buy')              AS alinan,
       coalesce(sum(f.quantity) FILTER (WHERE o.side = 'sell'), 0) AS satilan,
       round(sum(f.price * f.quantity) FILTER (WHERE o.side = 'buy'), 2) AS alis_tutari
FROM trade_order o JOIN fill f ON f.order_id = o.id JOIN asset a ON a.id = o.asset_id
WHERE o.portfolio_id = pg_temp.rid('portfoy')
GROUP BY a.symbol
ORDER BY a.symbol;

\echo '--- 2c: birden fazla hisseyle ilişkili haberler (GROUP BY ... HAVING)'
SELECT n.headline, string_agg(a.symbol, ', ' ORDER BY a.symbol) AS hisseler
FROM news n JOIN news_asset na ON na.news_id = n.id JOIN asset a ON a.id = na.asset_id
WHERE n.source = 'rapor'
GROUP BY n.id, n.headline
HAVING count(*) > 1;

-- -------------------------------------------------------------------------------------
-- 3 · Görünümler ve hesaplanan sonuçlar
-- -------------------------------------------------------------------------------------
\echo '--- 3a: position görünümü ve oturum saatindeki piyasa değeri'
SELECT a.symbol, p.net_qty, p.avg_cost,
       latest_price_as_of(pg_temp.rid('oturum'), p.asset_id) AS son_fiyat,
       round(p.net_qty * latest_price_as_of(pg_temp.rid('oturum'), p.asset_id), 2) AS piyasa_degeri
FROM position p JOIN asset a ON a.id = p.asset_id
WHERE p.portfolio_id = pg_temp.rid('portfoy')
ORDER BY a.symbol;

\echo '--- 3b: nakit (trg_fill_apply her gerçekleşmede günceller)'
SELECT cash FROM portfolio WHERE id = pg_temp.rid('portfoy');

\echo '--- 3c: portfolio_equity_curve'
SELECT at, equity FROM portfolio_equity_curve(pg_temp.rid('portfoy'));

\echo '--- 3d: portfolio_scorecard'
SELECT initial_cash, cash, market_value, equity, return_pct, max_drawdown_pct, orders_filled
FROM portfolio_scorecard(pg_temp.rid('portfoy'));

-- -------------------------------------------------------------------------------------
-- Yarışma: aynı hisselerde bir yapay zekâ ajanı ve bir insan
-- -------------------------------------------------------------------------------------
WITH c AS (
    INSERT INTO user_api_credential (user_id, provider_id, encrypted_key, key_last4)
    SELECT pg_temp.rid('rapor'), id, '\x00'::bytea, 'TEST' FROM llm_provider WHERE name = 'Anthropic'
    RETURNING id
)
INSERT INTO rapor_id SELECT 'anahtar', id FROM c;
WITH a AS (
    INSERT INTO agent (owner_user_id, name, model_id, credential_id, strategy_prompt)
    SELECT pg_temp.rid('rapor'), v.name, m.id, pg_temp.rid('anahtar'), 'Haberle yükselen hisseyi al, %5 düşüşte sat.'
    FROM llm_model m, (VALUES ('Momentum'), ('Temkinli')) v (name)
    WHERE m.model_code = 'claude-haiku-5-5'
    RETURNING id, name
)
INSERT INTO rapor_id SELECT lower(name), id FROM a;

WITH s AS (
    INSERT INTO sim_session (owner_user_id, mode, bar_timeframe, start_at, end_at, sim_time, status, initial_cash)
    VALUES (pg_temp.rid('rapor'), 'replay', '1d', '2025-03-03 05:00+00', '2025-03-10 05:00+00', '2025-03-03 21:00+00', 'paused', 10000)
    RETURNING id
)
INSERT INTO rapor_id SELECT 'yarisma_oturumu', id FROM s;
INSERT INTO session_asset VALUES (pg_temp.rid('yarisma_oturumu'), pg_temp.rid('RPRA')), (pg_temp.rid('yarisma_oturumu'), pg_temp.rid('RPRB'));
WITH c AS (
    INSERT INTO competition (created_by, session_id, anonymized, decision_interval)
    VALUES (pg_temp.rid('rapor'), pg_temp.rid('yarisma_oturumu'), true, interval '1 day') RETURNING id
)
INSERT INTO rapor_id SELECT 'yarisma', id FROM c;
INSERT INTO competition_asset VALUES (pg_temp.rid('yarisma'), pg_temp.rid('RPRA'), 'VARLIK_A'),
                                     (pg_temp.rid('yarisma'), pg_temp.rid('RPRB'), 'VARLIK_B');
WITH p AS (INSERT INTO portfolio (session_id, user_id) VALUES (pg_temp.rid('yarisma_oturumu'), NULL) RETURNING id)
INSERT INTO rapor_id SELECT 'ajan_portfoyu', id FROM p;
WITH p AS (INSERT INTO portfolio (session_id, user_id) VALUES (pg_temp.rid('yarisma_oturumu'), pg_temp.rid('rakip')) RETURNING id)
INSERT INTO rapor_id SELECT 'insan_portfoyu', id FROM p;
WITH c AS (
    INSERT INTO competitor (competition_id, portfolio_id, agent_id) VALUES
        (pg_temp.rid('yarisma'), pg_temp.rid('ajan_portfoyu'), pg_temp.rid('momentum')),
        (pg_temp.rid('yarisma'), pg_temp.rid('insan_portfoyu'), NULL)
    RETURNING id, agent_id
)
INSERT INTO rapor_id SELECT CASE WHEN agent_id IS NULL THEN 'insan' ELSE 'ajan' END, id FROM c;

-- Her tur: karar kaydı ve oturum saatinde değer anlık görüntüsü, sonra saat bir gün ilerler.
INSERT INTO agent_decision (competitor_id, sim_time, context_hash, context_max_ts, prompt_tokens, completion_tokens, rationale)
VALUES (pg_temp.rid('ajan'), '2025-03-03 21:00+00', '\x01'::bytea, '2025-03-03 21:00+00', 900, 120, 'VARLIK_A yükseliyor; 10 adet al.');
INSERT INTO competitor_equity VALUES (pg_temp.rid('ajan'), '2025-03-03 21:00+00', 10000), (pg_temp.rid('insan'), '2025-03-03 21:00+00', 10000);
UPDATE sim_session SET sim_time = '2025-03-04 21:00+00' WHERE id = pg_temp.rid('yarisma_oturumu');
INSERT INTO competitor_equity VALUES (pg_temp.rid('ajan'), '2025-03-04 21:00+00', 10150), (pg_temp.rid('insan'), '2025-03-04 21:00+00', 9900);
UPDATE sim_session SET sim_time = '2025-03-05 21:00+00' WHERE id = pg_temp.rid('yarisma_oturumu');
INSERT INTO competitor_equity VALUES (pg_temp.rid('ajan'), '2025-03-05 21:00+00', 10080), (pg_temp.rid('insan'), '2025-03-05 21:00+00', 9950);

\echo '--- 3e: competition_standing görünümü (son değer, getiri, en büyük düşüş)'
SELECT CASE WHEN s.agent_id IS NULL THEN 'insan' ELSE a.name END AS yarismaci,
       s.equity, s.return_pct, s.max_drawdown_pct, s.trade_count, s.contaminated
FROM competition_standing s LEFT JOIN agent a ON a.id = s.agent_id
WHERE s.competition_id = pg_temp.rid('yarisma')
ORDER BY s.equity DESC;

\echo '--- 3f: modelin bilgi kesim tarihi oturum başlangıcından sonra: yarışma "contaminated"'
SELECT c.id AS yarisma, c.contaminated, m.model_code, m.knowledge_cutoff, s.start_at::date AS oturum_baslangici
FROM competition c
JOIN sim_session s ON s.id = c.session_id
JOIN competitor k ON k.competition_id = c.id AND k.agent_id IS NOT NULL
JOIN agent a ON a.id = k.agent_id JOIN llm_model m ON m.id = a.model_id
WHERE c.id = pg_temp.rid('yarisma');

-- -------------------------------------------------------------------------------------
-- 4 · Hatalı veriyi reddeden kurallar. Her satır, denenen işlemin aldığı hatayı gösterir.
-- -------------------------------------------------------------------------------------
\echo '--- 4: tetikleyiciler ve kısıtlar'
SELECT kural, pg_temp.beklenen_hata(sorgu, beklenen) AS sonuc
FROM (VALUES
    ('Oturum saati geri alınamaz',
     format($q$UPDATE sim_session SET sim_time = '2025-03-05 21:00+00' WHERE id = %s$q$, pg_temp.rid('oturum')),
     'clock_moved_backwards'),
    ('Emir yalnızca oturum saatinde verilebilir',
     format($q$INSERT INTO trade_order (portfolio_id, asset_id, side, quantity, placed_at_sim)
               VALUES (%s, %s, 'buy', 1, '2025-03-03 21:00+00')$q$, pg_temp.rid('portfoy'), pg_temp.rid('RPRA')),
     'order_time_mismatch'),
    ('Gerçekleşme gelecekte olamaz',
     format($q$WITH o AS (INSERT INTO trade_order (portfolio_id, asset_id, side, quantity, placed_at_sim)
                          VALUES (%1$s, %2$s, 'buy', 1, '2025-03-07 21:00+00') RETURNING id)
               INSERT INTO fill (order_id, filled_at_sim, price, quantity)
               SELECT id, '2025-03-10 14:30+00', 110, 1 FROM o$q$, pg_temp.rid('portfoy'), pg_temp.rid('RPRA')),
     'fill_time_invalid'),
    ('Dönemlik alış limiti (5000) aşılamaz',
     format($q$WITH o AS (INSERT INTO trade_order (portfolio_id, asset_id, side, quantity, placed_at_sim)
                          VALUES (%1$s, %2$s, 'buy', 40, '2025-03-07 21:00+00') RETURNING id)
               INSERT INTO fill (order_id, filled_at_sim, price, quantity)
               SELECT id, '2025-03-07 21:00+00', 110, 40 FROM o$q$, pg_temp.rid('portfoy'), pg_temp.rid('RPRA')),
     'period_limit_exceeded'),
    ('Eldekinden fazla satılamaz',
     format($q$WITH o AS (INSERT INTO trade_order (portfolio_id, asset_id, side, quantity, placed_at_sim)
                          VALUES (%1$s, %2$s, 'sell', 100, '2025-03-07 21:00+00') RETURNING id)
               INSERT INTO fill (order_id, filled_at_sim, price, quantity)
               SELECT id, '2025-03-07 21:00+00', 52, 100 FROM o$q$, pg_temp.rid('portfoy'), pg_temp.rid('RPRB')),
     'insufficient_position'),
    ('Gerçekleşme kaydı değiştirilemez',
     format($q$UPDATE fill SET price = 1 WHERE order_id = %s$q$, pg_temp.rid('emir_alis_a')),
     'fill_is_immutable'),
    ('Gerçekleşme kaydı silinemez',
     format($q$DELETE FROM fill WHERE order_id = %s$q$, pg_temp.rid('emir_alis_a')),
     'fill_is_immutable'),
    ('Verilmiş emrin miktarı değişmez',
     format($q$UPDATE trade_order SET quantity = 1 WHERE id = %s$q$, pg_temp.rid('emir_alis_a')),
     'order_immutable'),
    ('Gerçekleşmiş emir iptal edilemez',
     format($q$UPDATE trade_order SET status = 'cancelled' WHERE id = %s$q$, pg_temp.rid('emir_alis_a')),
     'invalid_order_transition'),
    ('Fiyat çubuğunda en yüksek < kapanış olamaz (CHECK)',
     format($q$INSERT INTO price_bar (asset_id, timeframe, bar_start, bar_end, open, high, low, close, volume)
               VALUES (%s, '1d', '2025-03-10 14:30+00', '2025-03-10 21:00+00', 100, 99, 98, 101, 10)$q$, pg_temp.rid('RPRA')),
     '23514'),
    ('Nakit eksiye düşemez (CHECK cash >= 0)',
     format($q$UPDATE portfolio SET cash = -1 WHERE id = %s$q$, pg_temp.rid('portfoy')),
     '23514'),
    ('Ajan kararı saatten sonraki veriyi görmüş olamaz (CHECK)',
     format($q$INSERT INTO agent_decision (competitor_id, sim_time, context_hash, context_max_ts)
               VALUES (%s, '2025-03-05 21:00+00', '\x02'::bytea, '2025-03-06 21:00+00')$q$, pg_temp.rid('ajan')),
     '23514'),
    ('Ajan kararı oturum saatinde kaydedilir',
     format($q$INSERT INTO agent_decision (competitor_id, sim_time, context_hash, context_max_ts)
               VALUES (%s, '2025-03-04 21:00+00', '\x03'::bytea, '2025-03-04 21:00+00')$q$, pg_temp.rid('ajan')),
     'decision_time_mismatch'),
    ('Değer anlık görüntüsü oturum saatinde alınır',
     format($q$INSERT INTO competitor_equity VALUES (%s, '2025-03-07 21:00+00', 10000)$q$, pg_temp.rid('ajan')),
     'equity_time_mismatch'),
    ('Bir kullanıcı yarışmaya tek ajanla katılır',
     format($q$WITH p AS (INSERT INTO portfolio (session_id, user_id) VALUES (%1$s, NULL) RETURNING id)
               INSERT INTO competitor (competition_id, portfolio_id, agent_id) SELECT %2$s, id, %3$s FROM p$q$,
            pg_temp.rid('yarisma_oturumu'), pg_temp.rid('yarisma'), pg_temp.rid('temkinli')),
     'one_agent_per_user'),
    ('Yarışmadaki ajanın modeli değiştirilemez',
     format($q$UPDATE agent SET model_id = (SELECT id FROM llm_model WHERE model_code = 'claude-opus-5-5') WHERE id = %s$q$,
            pg_temp.rid('momentum')),
     'agent_locked_in_competition'),
    ('Ajan, model sağlayıcısına ait anahtarı kullanır',
     format($q$INSERT INTO agent (owner_user_id, name, model_id, credential_id, strategy_prompt)
               SELECT %1$s, 'Yanlış anahtar', id, %2$s, '-' FROM llm_model WHERE model_code = 'gpt-6.1-terra'$q$,
            pg_temp.rid('rapor'), pg_temp.rid('anahtar')),
     'credential_provider_mismatch'),
    ('Ajan başkasının anahtarını kullanamaz',
     format($q$INSERT INTO agent (owner_user_id, name, model_id, credential_id, strategy_prompt)
               SELECT %1$s, 'Ödünç', id, %2$s, '-' FROM llm_model WHERE model_code = 'claude-haiku-5-5'$q$,
            pg_temp.rid('rakip'), pg_temp.rid('anahtar')),
     'credential_not_owned'),
    ('Yarışma yalnızca oturumundaki hisseyi maskeleyebilir',
     format($q$INSERT INTO competition_asset VALUES (%s, %s, 'VARLIK_C')$q$, pg_temp.rid('yarisma'), pg_temp.rid('RPRC')),
     'competition_asset_not_in_session'),
    ('Aynı haber kaynağı ve kimliği iki kez yüklenemez (UNIQUE)',
     $q$INSERT INTO news (source, external_id, headline, url, published_at)
        VALUES ('rapor', 'r1', 'tekrar', 'https://example.com/r1', '2025-03-04 12:00+00')$q$,
     '23505')
) AS t (kural, sorgu, beklenen);

ROLLBACK;
