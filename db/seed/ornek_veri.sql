-- Örnek veri: beş kullanıcı, geçmişe dönük oturumlar, emirler, bir ajan yarışması ve canlı hesaplar.
--
-- Önce migration'lar ve kurgusal piyasa yüklenmiş olmalıdır (python -m app.ingest demo).
-- Çalıştırma (depo kökünden):
--   docker compose exec -T db psql -U tradeoff -d tradeoff -v ON_ERROR_STOP=1 < db/seed/ornek_veri.sql
--
-- Bakiye, emir durumu ve pozisyon elle yazılmaz: emirler uygulamadaki sırayla (saat → emir → fill)
-- girilir, gerisini tetikleyiciler hesaplar. Script tek bir transaction'dır; ya hepsi ya hiçbiri.
--
-- Örnek kullanıcıların parolası: ornek-parola-2026  (yalnızca yerel deneme içindir, sunucuya yüklemeyin)

BEGIN;
SET LOCAL client_min_messages = warning;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM asset WHERE symbol = 'ALFA') THEN
        RAISE EXCEPTION 'Önce kurgusal piyasayı yükleyin: python -m app.ingest demo';
    END IF;
    IF EXISTS (SELECT 1 FROM app_user WHERE email = 'ayse@example.com') THEN
        RAISE EXCEPTION 'Örnek veri zaten yüklü';
    END IF;
END $$;

-- ---------------------------------------------------------------------------------------------------
-- Yardımcı fonksiyonlar (geçici şemada; bağlantı kapanınca silinir)
-- ---------------------------------------------------------------------------------------------------

-- Oturum saatini ileri alır ve aradaki bölünme/temettüleri uygular.
CREATE FUNCTION pg_temp.ilerle(p_oturum bigint, p_hedef timestamptz) RETURNS void
LANGUAGE plpgsql AS $$
DECLARE
    onceki timestamptz;
BEGIN
    SELECT sim_time INTO onceki FROM sim_session WHERE id = p_oturum;
    IF p_hedef > onceki THEN
        UPDATE sim_session SET sim_time = p_hedef WHERE id = p_oturum;
        PERFORM apply_corporate_actions(p_oturum, onceki, p_hedef);
    END IF;
END $$;

-- Bekleyen emirleri sonraki günün açılışından gerçekleştirir (backend/app/trading/fills.py ile aynı kural).
CREATE FUNCTION pg_temp.gerceklestir(p_oturum bigint) RETURNS void
LANGUAGE plpgsql AS $$
DECLARE
    e record;
BEGIN
    FOR e IN
        SELECT o.id, o.quantity, b.bar_start,
               CASE WHEN o.order_type = 'market' THEN b.open
                    WHEN o.side = 'buy' THEN least(b.open, o.limit_price)
                    ELSE greatest(b.open, o.limit_price) END AS fiyat
        FROM trade_order o
        JOIN portfolio p   ON p.id = o.portfolio_id
        JOIN sim_session s ON s.id = p.session_id
        CROSS JOIN LATERAL (
            SELECT * FROM price_bar pb
            WHERE pb.asset_id = o.asset_id AND pb.timeframe = s.bar_timeframe
              AND pb.bar_start >= o.placed_at_sim AND pb.bar_end <= s.sim_time
              AND (o.order_type = 'market'
                   OR (o.side = 'buy' AND pb.low <= o.limit_price)
                   OR (o.side = 'sell' AND pb.high >= o.limit_price))
            ORDER BY pb.bar_start LIMIT 1) b
        WHERE s.id = p_oturum AND o.status = 'pending'
        ORDER BY o.id
    LOOP
        BEGIN
            INSERT INTO fill (order_id, filled_at_sim, price, quantity) VALUES (e.id, e.bar_start, e.fiyat, e.quantity);
        EXCEPTION
            WHEN check_violation THEN
                UPDATE trade_order SET status = 'rejected', reject_reason = 'insufficient_cash' WHERE id = e.id;
            WHEN raise_exception THEN
                UPDATE trade_order SET status = 'rejected', reject_reason = SQLERRM WHERE id = e.id;
        END;
    END LOOP;
END $$;

-- p_gun'den önceki son kapanış: emir bu anda verilir, p_gun'ün açılışından gerçekleşir.
CREATE FUNCTION pg_temp.onceki_kapanis(p_gun date) RETURNS timestamptz
LANGUAGE sql AS $$
    SELECT max(bar_end) FROM price_bar b JOIN asset a ON a.id = b.asset_id
    WHERE a.symbol = 'ALFA' AND b.timeframe = '1d' AND b.bar_start < p_gun
$$;

CREATE FUNCTION pg_temp.gun_sonu(p_gun date) RETURNS timestamptz
LANGUAGE sql AS $$
    SELECT min(bar_end) FROM price_bar b JOIN asset a ON a.id = b.asset_id
    WHERE a.symbol = 'ALFA' AND b.timeframe = '1d' AND b.bar_start >= p_gun
$$;

-- ---------------------------------------------------------------------------------------------------
-- 1. Kullanıcılar
-- ---------------------------------------------------------------------------------------------------
INSERT INTO app_user (email, password_hash, display_name)
SELECT v.email, '$argon2id$v=19$m=65536,t=3,p=4$8lNfqgUgdSTfZeQ8JKosqQ$CJQdE38rxN5jvBIr+R+FYcQwAbVVADQpcIx1lNlPbzs', v.ad
FROM (VALUES ('ayse@example.com',   'Ayşe Demir'),
             ('mehmet@example.com', 'Mehmet Kaya'),
             ('zeynep@example.com', 'Zeynep Arslan'),
             ('can@example.com',    'Can Yıldız'),
             ('elif@example.com',   'Elif Şahin')) AS v (email, ad);

-- ---------------------------------------------------------------------------------------------------
-- 2. Geçmişe dönük oturumlar: kullanıcı başına bir tane, 10.000 dolar
-- ---------------------------------------------------------------------------------------------------
INSERT INTO sim_session (owner_user_id, mode, bar_timeframe, start_at, end_at, sim_time, status, initial_cash,
                         period_length_days)
SELECT u.id, 'replay', '1d', v.bas, v.son, v.bas, 'running', 10000, v.donem
FROM (VALUES ('ayse@example.com',   '2025-01-06 00:00 America/New_York'::timestamptz, '2025-06-30 23:59 America/New_York'::timestamptz, NULL::int),
             ('mehmet@example.com', '2025-01-06 00:00 America/New_York',              '2025-04-30 23:59 America/New_York',              30),
             ('zeynep@example.com', '2025-01-06 00:00 America/New_York',              '2025-04-30 23:59 America/New_York',              NULL),
             ('can@example.com',    '2025-01-06 00:00 America/New_York',              '2025-04-30 23:59 America/New_York',              NULL),
             ('elif@example.com',   '2025-01-06 00:00 America/New_York',              '2025-04-30 23:59 America/New_York',              NULL)
     ) AS v (email, bas, son, donem)
JOIN app_user u ON u.email = v.email::citext;

INSERT INTO portfolio (session_id, user_id)
SELECT s.id, s.owner_user_id FROM sim_session s JOIN app_user u ON u.id = s.owner_user_id
WHERE s.mode = 'replay' AND u.email IN ('ayse@example.com', 'mehmet@example.com', 'zeynep@example.com',
                                        'can@example.com', 'elif@example.com');

-- Mehmet kendine 30 günlük dönemlerde sınır koydu: en fazla 4.000 dolarlık alış ve 4 emir.
INSERT INTO trading_period (session_id, period_no, starts_at, ends_at)
SELECT s.id, n + 1, s.start_at + n * interval '30 days', least(s.start_at + (n + 1) * interval '30 days', s.end_at)
FROM sim_session s JOIN app_user u ON u.id = s.owner_user_id
CROSS JOIN generate_series(0, 3) AS n
WHERE u.email = 'mehmet@example.com' AND s.mode = 'replay';

INSERT INTO period_limit (portfolio_id, period_id, max_buy_amount, max_sell_amount, max_orders)
SELECT p.id, tp.id, 4000, NULL, 4
FROM trading_period tp JOIN portfolio p ON p.session_id = tp.session_id
JOIN app_user u ON u.id = p.user_id
WHERE u.email = 'mehmet@example.com';

-- ---------------------------------------------------------------------------------------------------
-- 3. Emirler. Gün: emrin gerçekleşeceği ilk işlem günü; limit boşsa piyasa emri.
-- ---------------------------------------------------------------------------------------------------
CREATE TEMP TABLE emir_listesi (
    sira int GENERATED ALWAYS AS IDENTITY, email citext, gun date, sembol text, yon order_side, miktar numeric, sinir numeric
) ON COMMIT DROP;

INSERT INTO emir_listesi (email, gun, sembol, yon, miktar, sinir) VALUES
    -- Ayşe: uzun vadeli, bölünme ve temettüyü portföyünde taşıyor
    ('ayse@example.com',   '2025-01-08', 'ALFA', 'buy',  10,  NULL),
    ('ayse@example.com',   '2025-01-08', 'EPSN', 'buy',  100, NULL),
    ('ayse@example.com',   '2025-02-11', 'GAMA', 'buy',  30,  NULL),
    ('ayse@example.com',   '2025-03-28', 'ALFA', 'sell', 4,   NULL),
    ('ayse@example.com',   '2025-04-08', 'GAMA', 'sell', 30,  NULL),
    ('ayse@example.com',   '2025-04-22', 'ZETA', 'buy',  120, NULL),
    ('ayse@example.com',   '2025-05-16', 'ZETA', 'sell', 120, NULL),
    -- Mehmet: dönem limitine takılan bir alış
    ('mehmet@example.com', '2025-01-09', 'BETA', 'buy',  80,  NULL),
    ('mehmet@example.com', '2025-01-21', 'ALFA', 'buy',  6,   NULL),
    ('mehmet@example.com', '2025-02-20', 'BETA', 'sell', 80,  NULL),
    ('mehmet@example.com', '2025-02-25', 'ZETA', 'buy',  150, NULL),
    ('mehmet@example.com', '2025-03-25', 'ZETA', 'sell', 150, NULL),
    ('mehmet@example.com', '2025-04-02', 'DLTA', 'buy',  25,  NULL),
    ('mehmet@example.com', '2025-04-22', 'DLTA', 'sell', 25,  NULL),
    -- Zeynep: limit emirleri kullanıyor, biri hiç gerçekleşmiyor
    ('zeynep@example.com', '2025-01-10', 'DLTA', 'buy',  40,  96.50),
    ('zeynep@example.com', '2025-01-28', 'DLTA', 'sell', 40,  103.00),
    ('zeynep@example.com', '2025-02-12', 'BETA', 'buy',  150, 24.00),
    ('zeynep@example.com', '2025-03-14', 'BETA', 'sell', 150, 28.00),
    ('zeynep@example.com', '2025-04-01', 'ALFA', 'buy',  5,   300.00),
    ('zeynep@example.com', '2025-04-03', 'ZETA', 'buy',  100, NULL),
    ('zeynep@example.com', '2025-04-24', 'ZETA', 'sell', 100, NULL),
    -- Can: yükselişin peşinden gidiyor, parasından büyük emir veriyor
    ('can@example.com',    '2025-01-21', 'ALFA', 'buy',  12,  NULL),
    ('can@example.com',    '2025-02-04', 'ALFA', 'buy',  30,  NULL),
    ('can@example.com',    '2025-03-04', 'ALFA', 'sell', 12,  NULL),
    ('can@example.com',    '2025-03-21', 'BETA', 'buy',  200, NULL),
    ('can@example.com',    '2025-04-25', 'BETA', 'sell', 200, NULL),
    ('can@example.com',    '2025-04-28', 'GAMA', 'sell', 10,  NULL),
    -- Elif: küçük ve sık işlemler
    ('elif@example.com',   '2025-01-14', 'EPSN', 'buy',  120, NULL),
    ('elif@example.com',   '2025-01-21', 'EPSN', 'sell', 120, NULL),
    ('elif@example.com',   '2025-02-04', 'GAMA', 'buy',  50,  NULL),
    ('elif@example.com',   '2025-02-21', 'GAMA', 'sell', 50,  NULL),
    ('elif@example.com',   '2025-03-04', 'DLTA', 'buy',  30,  NULL),
    ('elif@example.com',   '2025-03-25', 'DLTA', 'sell', 30,  NULL),
    ('elif@example.com',   '2025-04-04', 'ZETA', 'buy',  90,  NULL),
    ('elif@example.com',   '2025-04-29', 'ZETA', 'sell', 90,  NULL);

DO $$
DECLARE
    e record;
BEGIN
    FOR e IN
        SELECT l.*, p.id AS portfoy, s.id AS oturum, a.id AS varlik
        FROM emir_listesi l
        JOIN app_user u    ON u.email = l.email
        JOIN sim_session s ON s.owner_user_id = u.id AND s.mode = 'replay'
        JOIN portfolio p   ON p.session_id = s.id
        JOIN asset a       ON a.symbol = l.sembol
        ORDER BY l.email, l.gun, l.sira
    LOOP
        -- Emir verilmeden önceki güne kadar bekleyen limit emirleri gerçekleşebilir.
        PERFORM pg_temp.ilerle(e.oturum, pg_temp.onceki_kapanis(e.gun));
        PERFORM pg_temp.gerceklestir(e.oturum);
        INSERT INTO trade_order (portfolio_id, asset_id, side, order_type, quantity, limit_price, placed_at_sim)
        SELECT e.portfoy, e.varlik, e.yon, (CASE WHEN e.sinir IS NULL THEN 'market' ELSE 'limit' END)::order_type,
               e.miktar, e.sinir, s.sim_time
        FROM sim_session s WHERE s.id = e.oturum;
        PERFORM pg_temp.ilerle(e.oturum, pg_temp.gun_sonu(e.gun));
        PERFORM pg_temp.gerceklestir(e.oturum);
    END LOOP;

    -- Oturumlar dönem sonuna kadar ilerler; bekleyen son limit emri iptal edilir ve oturum kapanır.
    -- Ayşe'ninki açık kalır: uygulamada kaldığı yerden devam edilebilir.
    FOR e IN
        SELECT s.id AS oturum, s.end_at, u.email
        FROM sim_session s JOIN app_user u ON u.id = s.owner_user_id
        WHERE s.mode = 'replay' AND u.email IN (SELECT email FROM emir_listesi)
    LOOP
        IF e.email = 'ayse@example.com' THEN
            PERFORM pg_temp.ilerle(e.oturum, pg_temp.gun_sonu('2025-06-16'));
            UPDATE sim_session SET status = 'paused' WHERE id = e.oturum;
        ELSE
            PERFORM pg_temp.ilerle(e.oturum, e.end_at);
            PERFORM pg_temp.gerceklestir(e.oturum);
            UPDATE trade_order o SET status = 'cancelled' FROM portfolio p
            WHERE p.id = o.portfolio_id AND p.session_id = e.oturum AND o.status = 'pending';
            UPDATE sim_session SET status = 'finished' WHERE id = e.oturum;
        END IF;
    END LOOP;
END $$;

-- ---------------------------------------------------------------------------------------------------
-- 4. Yarışma: üç ajan ve bir insan, aynı dönem, aynı para, iki haftada bir karar
-- ---------------------------------------------------------------------------------------------------
INSERT INTO user_api_credential (user_id, provider_id, encrypted_key, key_last4)
SELECT u.id, pr.id, '\x00'::bytea, 'DEMO'  -- gerçek anahtar değildir
FROM (VALUES ('ayse@example.com', 'Anthropic'), ('mehmet@example.com', 'OpenAI'),
             ('can@example.com', 'Anthropic')) AS v (email, saglayici)
JOIN app_user u ON u.email = v.email::citext
JOIN llm_provider pr ON pr.name = v.saglayici;

INSERT INTO agent (owner_user_id, name, model_id, credential_id, strategy_prompt)
SELECT u.id, v.ad, m.id, c.id, v.strateji
FROM (VALUES ('ayse@example.com',   'Temkinli',  'claude-opus-5-5',  'Küçük miktarlarla işlem yap, nakdin yarısını koru.'),
             ('mehmet@example.com', 'Momentum',  'gpt-6.2-sol',      'Yükselen hisseyi al, düşmeye başlayınca sat.'),
             ('can@example.com',    'Haberci',   'claude-haiku-5-5', 'Yalnızca olumlu haberi olan hisseyi al.')
     ) AS v (email, ad, model, strateji)
JOIN app_user u ON u.email = v.email::citext
JOIN llm_model m ON m.model_code = v.model
JOIN user_api_credential c ON c.user_id = u.id AND c.provider_id = m.provider_id;

DO $$
DECLARE
    zeynep      bigint := (SELECT id FROM app_user WHERE email = 'zeynep@example.com');
    oturum      bigint;
    yarisma     bigint;
    portfoy     bigint;
    karar       bigint;
    tur         record;
    k           record;
BEGIN
    INSERT INTO sim_session (owner_user_id, mode, bar_timeframe, start_at, end_at, sim_time, status, initial_cash)
    VALUES (zeynep, 'replay', '1d', '2025-01-06 00:00 America/New_York', '2025-03-31 23:59 America/New_York',
            '2025-01-06 00:00 America/New_York', 'running', 10000)
    RETURNING id INTO oturum;

    INSERT INTO session_asset (session_id, asset_id)
    SELECT oturum, id FROM asset WHERE symbol IN ('ALFA', 'BETA', 'GAMA', 'ZETA');

    INSERT INTO competition (created_by, session_id, anonymized, decision_interval)
    VALUES (zeynep, oturum, true, interval '14 days') RETURNING id INTO yarisma;

    INSERT INTO competition_asset (competition_id, asset_id, masked_symbol)
    SELECT yarisma, a.id, v.maske
    FROM (VALUES ('GAMA', 'TKR_01'), ('ALFA', 'TKR_02'), ('ZETA', 'TKR_03'), ('BETA', 'TKR_04')) AS v (sembol, maske)
    JOIN asset a ON a.symbol = v.sembol;

    INSERT INTO portfolio (session_id, user_id) VALUES (oturum, zeynep) RETURNING id INTO portfoy;
    INSERT INTO competitor (competition_id, portfolio_id) VALUES (yarisma, portfoy);
    FOR k IN SELECT ag.id FROM agent ag JOIN app_user u ON u.id = ag.owner_user_id
             WHERE u.email IN ('ayse@example.com', 'mehmet@example.com', 'can@example.com') ORDER BY ag.id
    LOOP
        INSERT INTO portfolio (session_id) VALUES (oturum) RETURNING id INTO portfoy;
        INSERT INTO competitor (competition_id, portfolio_id, agent_id) VALUES (yarisma, portfoy, k.id);
    END LOOP;

    FOR tur IN SELECT * FROM (VALUES (1, '2025-01-08'::date), (2, '2025-01-22'), (3, '2025-02-05'),
                                     (4, '2025-02-19'), (5, '2025-03-05'), (6, '2025-03-19')) AS t (no, gun)
    LOOP
        PERFORM pg_temp.ilerle(oturum, pg_temp.onceki_kapanis(tur.gun));
        FOR k IN
            SELECT v.*, c.id AS yarismaci, c.portfolio_id, c.agent_id, a.id AS varlik
            FROM (VALUES
                (1, 'Temkinli', 'GAMA', 'buy',  30, 1850, 190, 'Fiyat sakin, küçük bir pozisyonla başlıyorum.'),
                (1, 'Momentum', 'ALFA', 'buy',  15, 1790, 240, 'Son günlerde belirgin yükseliş var.'),
                (1, 'Haberci',  'ZETA', 'buy',  200, 2100, 310, 'Olumlu haber fiyatlanmamış görünüyor.'),
                (2, 'Temkinli', NULL,   NULL,   NULL, 1920, 120, 'Bekliyorum; nakit oranı hedefte.'),
                (2, 'Momentum', 'ALFA', 'buy',  8,  1880, 205, 'Yükseliş sürüyor, pozisyonu artırıyorum.'),
                (2, 'Haberci',  NULL,   NULL,   NULL, 2210, 140, 'Yeni haber yok.'),
                (3, 'Temkinli', 'BETA', 'buy',  60, 1985, 215, 'İkinci bir hisseyle riski bölüyorum.'),
                (3, 'Momentum', NULL,   NULL,   NULL, 1910, 130, 'Yükseliş yavaşladı, bekliyorum.'),
                (3, 'Haberci',  'ZETA', 'sell', 100, 2260, 260, 'Haber etkisi geçti, yarısını satıyorum.'),
                (4, 'Temkinli', NULL,   NULL,   NULL, 2010, 110, 'Pozisyonlar hedefte.'),
                (4, 'Momentum', 'ALFA', 'sell', 10, 1975, 235, 'Zirveden dönüş başladı, azaltıyorum.'),
                (4, 'Haberci',  'BETA', 'buy',  120, 2305, 290, 'Yeni ürün haberi olumlu.'),
                (5, 'Temkinli', 'GAMA', 'sell', 30, 2040, 225, 'Hisse zayıf kaldı, çıkıyorum.'),
                (5, 'Momentum', 'ZETA', 'buy',  150, 1990, 220, 'Yeni yükseliş ZETA tarafında.'),
                (5, 'Haberci',  NULL,   NULL,   NULL, 2330, 135, 'Yeni haber yok.'),
                (6, 'Temkinli', NULL,   NULL,   NULL, 2065, 115, 'Pozisyonu koruyorum.'),
                (6, 'Momentum', NULL,   NULL,   NULL, 2005, 125, 'Yükseliş sürüyor, tutuyorum.'),
                (6, 'Haberci',  'BETA', 'sell', 120, 2360, 255, 'Haber fiyatlandı, kârı alıyorum.')
            ) AS v (tur, ajan, sembol, yon, miktar, girdi, cikti, gerekce)
            JOIN agent ag     ON ag.name = v.ajan
            JOIN competitor c ON c.agent_id = ag.id AND c.competition_id = yarisma
            LEFT JOIN asset a ON a.symbol = v.sembol
            WHERE v.tur = tur.no
            ORDER BY c.id
        LOOP
            INSERT INTO agent_decision (competitor_id, sim_time, context_hash, context_max_ts, prompt_tokens,
                                        completion_tokens, raw_response, rationale)
            SELECT k.yarismaci, s.sim_time, sha256((k.ajan || tur.no)::bytea), s.sim_time, k.girdi, k.cikti,
                   jsonb_build_object('rationale', k.gerekce), k.gerekce
            FROM sim_session s WHERE s.id = oturum
            RETURNING id INTO karar;
            IF k.varlik IS NOT NULL THEN
                INSERT INTO trade_order (portfolio_id, asset_id, side, quantity, placed_at_sim, decision_id)
                SELECT k.portfolio_id, k.varlik, k.yon::order_side, k.miktar, s.sim_time, karar
                FROM sim_session s WHERE s.id = oturum;
            END IF;
            IF tur.no = 4 AND k.ajan = 'Momentum' THEN
                INSERT INTO agent_lesson (agent_id, source_decision_id, lesson, created_at_sim)
                SELECT k.agent_id, karar, 'Zirveden dönüşte pozisyonun yarısından fazlasını azalt.', s.sim_time
                FROM sim_session s WHERE s.id = oturum;
            END IF;
        END LOOP;
        -- İnsan yarışmacı iki turda işlem yapıyor.
        IF tur.no IN (1, 5) THEN
            INSERT INTO trade_order (portfolio_id, asset_id, side, quantity, placed_at_sim)
            SELECT c.portfolio_id, a.id, (CASE tur.no WHEN 1 THEN 'buy' ELSE 'sell' END)::order_side, 200, s.sim_time
            FROM competitor c JOIN sim_session s ON s.id = oturum JOIN asset a ON a.symbol = 'BETA'
            WHERE c.competition_id = yarisma AND c.agent_id IS NULL;
        END IF;
        PERFORM pg_temp.ilerle(oturum, pg_temp.gun_sonu(tur.gun));
        PERFORM pg_temp.gerceklestir(oturum);
        INSERT INTO competitor_equity (competitor_id, sim_time, equity)
        SELECT c.id, s.sim_time,
               round(p.cash + coalesce((SELECT sum(pos.net_qty * latest_price_as_of(oturum, pos.asset_id))
                                        FROM position pos WHERE pos.portfolio_id = p.id), 0), 2)
        FROM competitor c JOIN portfolio p ON p.id = c.portfolio_id JOIN sim_session s ON s.id = oturum
        WHERE c.competition_id = yarisma;
    END LOOP;

    UPDATE sim_session SET sim_time = end_at, status = 'finished' WHERE id = oturum;
    INSERT INTO competitor_equity (competitor_id, sim_time, equity)
    SELECT c.id, s.sim_time,
           round(p.cash + coalesce((SELECT sum(pos.net_qty * latest_price_as_of(oturum, pos.asset_id))
                                    FROM position pos WHERE pos.portfolio_id = p.id), 0), 2)
    FROM competitor c JOIN portfolio p ON p.id = c.portfolio_id JOIN sim_session s ON s.id = oturum
    WHERE c.competition_id = yarisma;
END $$;

-- ---------------------------------------------------------------------------------------------------
-- 5. Karne: kapanan her işlem (tam satış) için kural değerlendirmesi ve alıştan önceki 3 günün haberleri
-- ---------------------------------------------------------------------------------------------------
WITH islem AS (
    SELECT o.portfolio_id, o.asset_id, o.side, f.id AS fill_id, f.price, f.quantity, f.filled_at_sim
    FROM fill f
    JOIN trade_order o ON o.id = f.order_id
    JOIN portfolio p   ON p.id = o.portfolio_id
    JOIN app_user u    ON u.id = p.user_id
    JOIN sim_session s ON s.id = p.session_id AND s.mode = 'replay'
    WHERE u.email IN ('ayse@example.com', 'mehmet@example.com', 'zeynep@example.com', 'can@example.com', 'elif@example.com')
), eslesme AS (
    SELECT satis.portfolio_id, satis.asset_id, alis.fill_id AS alis_id, satis.fill_id AS satis_id,
           round((satis.price - alis.price) * satis.quantity, 2) AS kar,
           (satis.price / alis.price - 1) * 100 AS yuzde
    FROM islem satis
    CROSS JOIN LATERAL (
        SELECT * FROM islem a
        WHERE a.portfolio_id = satis.portfolio_id AND a.asset_id = satis.asset_id AND a.side = 'buy'
          AND a.filled_at_sim < satis.filled_at_sim
        ORDER BY a.filled_at_sim DESC LIMIT 1) alis
    WHERE satis.side = 'sell'
)
INSERT INTO trade_review (portfolio_id, asset_id, open_fill_id, close_fill_id, review_type, pnl, body)
SELECT portfolio_id, asset_id, alis_id, satis_id, 'rule', kar,
       format('[result] %s $%s (%s%%).', CASE WHEN kar >= 0 THEN 'Gained' ELSE 'Lost' END,
              to_char(abs(kar), 'FM999,990.00'), to_char(yuzde, 'SFM990.0'))
FROM eslesme;

INSERT INTO trade_review_news (review_id, news_id)
SELECT r.id, n.id
FROM trade_review r
JOIN fill f        ON f.id = r.open_fill_id
JOIN news_asset na ON na.asset_id = r.asset_id
JOIN news n        ON n.id = na.news_id
WHERE n.published_at BETWEEN f.filled_at_sim - interval '3 days' AND f.filled_at_sim
ON CONFLICT DO NOTHING;

-- ---------------------------------------------------------------------------------------------------
-- 6. Canlı hesaplar: saklı yordamla açılır. Akış kapalıyken de sıralama görünsün diye son fiyatlar girilir.
-- ---------------------------------------------------------------------------------------------------
INSERT INTO live_quote (asset_id, price, open_24h, quoted_at)
SELECT a.id, v.fiyat, v.onceki, now()
FROM (VALUES ('BTC', 46363.02, 47927.91), ('ETH', 1423.43, 1478.07), ('SOL', 56.42, 57.83),
             ('BNB', 439.87, 450.80), ('XRP', 0.7568, 0.7910), ('AVAX', 5.616, 5.778)) AS v (sembol, fiyat, onceki)
JOIN asset a ON a.symbol = v.sembol
ON CONFLICT (asset_id) DO NOTHING;

DO $$
DECLARE
    k       record;
    hesap   bigint;
    emir_id bigint;
BEGIN
    FOR k IN
        SELECT u.id AS kullanici, v.*, q.asset_id, q.price
        FROM (VALUES ('ayse@example.com',   'BTC',  0.0900, 0.985), ('mehmet@example.com', 'ETH', 2.5000, 1.020),
                     ('zeynep@example.com', 'SOL',  80.0000, 0.970), ('can@example.com',   'XRP', 9000.0000, 1.035),
                     ('elif@example.com',   'BNB',  6.0000, 0.992)) AS v (email, sembol, miktar, oran)
        JOIN app_user u   ON u.email = v.email::citext
        JOIN asset a      ON a.symbol = v.sembol
        JOIN live_quote q ON q.asset_id = a.id
        ORDER BY u.id
    LOOP
        hesap := NULL;
        CALL open_main_account(k.kullanici, 10000, now() - interval '1 day', hesap);
        INSERT INTO trade_order (portfolio_id, asset_id, side, quantity, placed_at_sim)
        SELECT p.id, k.asset_id, 'buy', k.miktar, s.sim_time
        FROM portfolio p JOIN sim_session s ON s.id = p.session_id WHERE s.id = hesap
        RETURNING id INTO emir_id;
        INSERT INTO fill (order_id, filled_at_sim, price, quantity)
        SELECT emir_id, s.sim_time, round(k.price * k.oran, 4), k.miktar FROM sim_session s WHERE s.id = hesap;
        UPDATE sim_session SET sim_time = greatest(now(), (SELECT max(quoted_at) FROM live_quote)) WHERE id = hesap;
    END LOOP;
END $$;

COMMIT;
