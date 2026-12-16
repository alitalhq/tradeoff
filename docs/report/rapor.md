<div class="kapak">

**BLM3001 Veritabanı Yönetim Sistemleri**

# Tradeoff · Proje Raporu

**Ad Soyad:** Ahmet Bilal Yazıcıoğlu · **Öğrenci Numarası:** 170424014\
**Ad Soyad:** Ali Talha Yurtseven · **Öğrenci Numarası:** 170424526\
**Dönem:** 2026–2027 Güz · **Tarih:** 16.12.2026\
**Kaynak kod:** github.com/alitalhq/tradeoff

</div>

## 1 Projenin amacı

Tradeoff, gerçek para kullanmadan alım satım yapılan bir işlem simülasyonudur. Kullanıcı hesap
açtığında ona sanal para verilir; amaç bu parayı canlı piyasada alıp satarak katlamaktır. Fiyatlar,
haberler ve şirket olayları yalnızca oturum saatine kadar görünür; bir kararın iyi olup olmadığı,
kararın verildiği anda bilinenlerle değerlendirilir. Aynı veritabanı üzerinde dört kullanım biçimi
vardır:

- **Canlı hesap (ana ekran):** her kullanıcıya ilk girişte 10.000 dolarlık bir hesap açılır.
  Binance'in herkese açık piyasa verisiyle altı kripto parada (BTC, ETH, SOL, BNB, XRP, AVAX)
  saniyelik fiyatlarla işlem yapılır; emir, verildikten sonra gelen ilk canlı fiyattan, genellikle
  bir saniye içinde gerçekleşir. Sıralama sayfası herkesin hesap değerini gösterir. Kullanıcı
  isterse hesabını kapatıp yeniden başlayabilir.
- **Zaman Makinesi (pratik):** geçmişe dönük oturum. Oturum saati yalnızca ileri gider; emir oturum saatinde
  verilir, bir sonraki çubuğun açılış fiyatından gerçekleşir. İsteğe bağlı dönemlik alış, satış ve emir
  sayısı limitleri kontrolsüz işlem yapılmasını engeller.
- **Arena (pratik):** kullanıcıların kendi API anahtarlarıyla tanımladığı yapay zekâ ajanları aynı geçmiş
  dönemde, aynı parayla ve aynı turlarda yarışır. İnsan kullanıcı da yarışmaya katılabilir.

İşlemler kapandıkça sistem bir **karne** üretir: her kapanan işlem kurallarla değerlendirilir
(erken çıkış, zararı kesme, haber olmadan alım, yükselişin peşinden gitme…), istenirse bir dil modeli
yalnızca oturum saatine kadarki bilgiyle yorum yazar.

Raporda veritabanı tasarımını, normalizasyon çalışmasını, veri bütünlüğünü sağlayan tetikleyici ve
kısıtları, "geleceği görme" engelini, uygulama ekranlarını ve testleri anlatıyoruz. Rapordaki bütün
sorgu sonuçları depodaki SQL dosyalarının (`docs/report/sql/`) gerçek çıktısıdır ve
`docs/report/build.sh` ile yeniden üretilebilir.

## 2 Sistem mimarisi

| Katman | Teknoloji | Görevi |
|---|---|---|
| Veritabanı | PostgreSQL 16 | Şema, kısıtlar, 19 tetikleyici, zamana bağlı okuma fonksiyonları, görünümler |
| Sunucu | Python 3.12, FastAPI, psycopg 3 | REST API, WebSocket, oturum saati motoru, canlı fiyat akışı, ajan turları, veri yükleme |
| İstemci | React 19, TypeScript, TanStack Query | Alım satım, sıralama, Zaman Makinesi, Arena ve karne ekranları |
| Yayın | Docker Compose, Caddy | HTTPS, statik dosyalar, `/api` ve `/ws` yönlendirmesi, yedekleme |

Sunucu ORM kullanmaz; bütün sorgular açık SQL'dir ve iş kurallarının mümkün olanı veritabanında
durur. Böylece bir kural API'yi atlayan bir yazma işleminde de geçerlidir. Şema numaralı
migration dosyalarıyla (`db/migrations/000…014`) kurulur; uygulanan dosyalar `schema_migration`
tablosunda izlenir.

Bir oturumun saati ilerlediğinde sunucu sırasıyla: bekleyen emirleri yeni çubuğun açılışından
gerçekleştirir (`fill`), bölünme ve temettüleri portföye uygular (`corporate_action_applied`),
oturum saatini günceller ve değişiklikleri WebSocket ile istemciye iletir (saat, çubuk, haber,
gerçekleşme, dönem mesajları).

## 3 Veri kaynakları ve yükleme

Piyasa verisi üç yoldan gelir:

- **Binance canlı verisi (kripto):** anahtar gerektirmeyen herkese açık uç noktalar. Sunucu açılırken
  her coin için son yaklaşık 16 saatin dakikalık çubuklarını REST ile yükler, ardından tek bir
  WebSocket bağlantısıyla iki akışı dinler: saniyede bir gelen fiyat (`miniTicker`) `live_quote`
  tablosuna, kapanan her dakika (`kline_1m`) `price_bar` tablosuna yazılır. Bağlantı koparsa artan
  bekleme süresiyle yeniden bağlanır ve aradaki boşluğu yine REST ile doldurur. Hacim dolar cinsinden
  tam sayı olarak saklanır, çünkü `price_bar.volume` bir tam sayı sütunudur.

- **Alpaca Market Data:** hisse listesi, günlük/saatlik/dakikalık çubuklar, Benzinga haberleri,
  bölünme ve temettüler. `python -m app.ingest assets | bars | news | actions` komutlarıyla yüklenir.
  Fiyatlar düzeltilmemiş (raw) alınır; bölünmeler `corporate_action` üzerinden uygulanır, böylece
  oturum saatinden sonra yapılan bir bölünme geçmiş fiyatları değiştirmez.
- **Kurgusal demo piyasası:** API anahtarı gerektirmeyen altı şirket (ALFA, BETA, GAMA, DLTA, EPSN,
  ZETA), iki yıllık saatlik ve günlük çubuk, fiyatı etkileyen Türkçe haberler, bir 2:1 bölünme ve
  çeyreklik temettüler. `python -m app.ingest demo` yaklaşık bir saniyede 25.364 satır yükler.

Yükleme tekrar çalıştırılabilir: doğal anahtarlar (`price_bar` birincil anahtarı, `news (source,
external_id)`, `corporate_action (asset_id, action_type, effective_at)`) üzerinde `ON CONFLICT DO
NOTHING` kullanılır; ikinci çalıştırma yeni satır eklemez. Her çalıştırma `ingest_run` tablosuna
kaynağı, parametreleri, eklenen ve atlanan satır sayısı ve varsa hatasıyla kaydedilir. Haberin
`published_at` alanı ilk yayın zamanıdır; sonradan yapılan düzeltmeler habere geleceğin bilgisini
taşıyamaz.

## 4 Veritabanı tasarımı

### 4.1 ER diyagramı

Diyagram migration'lar uygulanmış veritabanının kataloğundan (`pg_constraint`) üretilir
(`docs/report/er_diagram.py`); her kutuda tablonun anahtar sütunları, oklarda yabancı anahtarlar
vardır. PK birincil anahtarı, FK yabancı anahtarı, UQ benzersizlik kısıtını gösterir.

![Tradeoff ER diyagramı: 32 uygulama tablosu ve 47 yabancı anahtar](er.svg){.genis}

### 4.2 Tablolar

Şemada 32 uygulama tablosu vardır (`schema_migration` teknik takip tablosu ve `price_bar`'ın yıllara
göre fiziksel bölümleri hariç).

| Alan | Tablo | Tuttuğu bilgi |
|---|---|---|
| Kullanıcı | `app_user` | Hesap; e-posta `citext` ile büyük küçük harfe duyarsız benzersiz |
| | `user_session` | Oturum çerezi; belirtecin yalnızca özeti (`token_hash`) saklanır |
| | `user_api_credential` | Kullanıcının sağlayıcı başına şifreli API anahtarı ve son dört karakteri |
| Model | `llm_provider`, `llm_model` | Sağlayıcılar ve modeller, modelin bilgi kesim tarihi |
| Piyasa | `sector`, `exchange`, `asset` | Hisse ve tanım tabloları |
| | `price_bar` | OHLCV çubuğu; PK `(asset_id, timeframe, bar_start)`, yıllara göre bölümlenmiş |
| | `live_quote` | Coin başına en son canlı fiyat, 24 saat önceki fiyat ve fiyatın geldiği an |
| | `corporate_action` | Bölünme (`ratio`) veya temettü (`amount`) |
| | `news`, `news_asset` | Haber ve haberin ilgili olduğu hisseler (çoktan çoğa) |
| | `ingest_run` | Veri yükleme günlüğü |
| Oturum | `sim_session` | Canlı veya geçmişe dönük oturum, oturum saati `sim_time`, durum; `is_main` kullanıcının ana hesabı |
| | `session_asset` | Oturumun işlem yapılabilen hisseleri (boşsa hepsi) |
| | `trading_period`, `period_limit` | Oturumun dönemleri ve portföyün dönemlik limitleri |
| İşlem | `portfolio` | İnsan veya ajan portföyü, nakit |
| | `trade_order` | Emir; piyasa veya limit, durum, red nedeni, varsa ajan kararı |
| | `fill` | Gerçekleşme; değiştirilemez, silinemez defter |
| | `corporate_action_applied` | Bölünme veya temettünün bir portföye uygulanışı |
| Arena | `agent`, `agent_lesson` | Ajan (model, anahtar, strateji) ve ajanın çıkardığı dersler |
| | `competition`, `competition_asset` | Yarışma ayarları ve maskelenmiş semboller |
| | `competitor`, `competitor_equity` | Katılımcı (ajan veya insan) ve tur sonundaki değeri |
| | `agent_decision` | Her ajan çağrısı: zaman, bağlamın özeti ve en geç zamanı, cevap |
| Değerlendirme | `trade_review`, `trade_review_news` | Kapanan işlemin kural/LLM değerlendirmesi ve ilgili haberler |
| | `report_comment` | Karne için dil modelinin yorumu, yazıldığı oturum saati |

Ara rapordan sonra eklenen tablolar: `session_asset`, `corporate_action_applied`,
`competitor_equity`, `user_session`, `ingest_run`, `report_comment` ve `live_quote`.

### 4.3 Görünümler ve fonksiyonlar

| Nesne | Tür | Açıklama |
|---|---|---|
| `position` | görünüm | Gerçekleşmelerden ve bölünmelerden portföy-hisse başına net miktar ve ortalama maliyet |
| `competition_standing` | görünüm | Yarışmacının son değeri, getirisi, en büyük düşüşü, işlem sayısı |
| `account_leaderboard` | görünüm | Açık ana hesapların nakit + coinlerin güncel değeri; sıralama sayfası |
| `bars_as_of`, `news_as_of`, `latest_price_as_of` | fonksiyon | Oturum saatine kadar kapanmış çubuklar, yayımlanmış haberler, son fiyat (canlı oturumda saatin ulaştığı son canlı fiyat) |
| `period_limit_for` | fonksiyon | Bir anda geçerli dönem limiti |
| `apply_corporate_actions` | fonksiyon | Saat ilerlerken bölünme ve temettüleri portföylere uygular |
| `portfolio_equity_curve` | fonksiyon | Portföy değerinin oturum boyunca seyri |
| `portfolio_scorecard` | fonksiyon | Karnenin özet sayıları (getiri, kazanma oranı, en büyük düşüş…) |
| `open_main_account`, `reset_main_account` | saklı yordam | Ana hesabı açar; baştan başlarken eskisini kapatıp yenisini açar (API de bunları çağırır) |

### 4.4 Fiziksel tasarım

`price_bar` en büyük tablodur. `bar_start` üzerinden yıllara göre bölümlenmiştir
(`price_bar_2016` … `price_bar_2027`, `price_bar_default`); zamana bağlı sorgular yalnızca ilgili
yılın bölümünü okur. Her bölümde `(asset_id, timeframe, bar_end)` indeksi vardır, çünkü oturum
saati kontrolü çubuğun bitiş zamanına göre yapılır. Emirler için `(portfolio_id, placed_at_sim)`
ve yalnızca bekleyen emirleri kapsayan kısmi bir indeks (`WHERE status = 'pending'`) tanımlıdır.
Bölümleme bir normalizasyon adımı değil, fiziksel saklama tercihidir.

## 5 Normalizasyon

Ara Rapor 1'deki beş örneği (`HaberHam`, `FiyatHam`, `VarlikHam`, `ModelHam`, `AjanKatilim`)
`docs/report/sql/01_normalization.sql` ile çalıştırılabilir hâle getirdik. Script ayrı bir
`normalization_demo` şeması kurar, ham tabloları örnek kayıtlarla doldurur, anomalileri gösterir,
tabloları ayrıştırır ve ayrıştırmanın kayıpsız olduğunu doğrular. Projenin asıl tablolarına
dokunmaz.

| Örnek | Bağımlılık | İhlal | Ayrıştırma |
|---|---|---|---|
| HaberHam | `asset_ids` virgüllü liste | 1NF | `news`, `news_asset` |
| FiyatHam | `asset_id → symbol, asset_name` (bileşik anahtarın parçasına bağlı) | 2NF | `asset`, `price_bar` |
| VarlikHam | `asset_id → sector_id → sector_name`, `exchange_id → timezone` | 3NF | `sector`, `exchange`, `asset` |
| ModelHam | `provider_id → provider_name`, aday anahtar `(provider_id, model_code)` | 2NF | `llm_provider`, `llm_model` |
| AjanKatilim | `agent_id → owner_user_id`, `agent_id` süper anahtar değil | BCNF | `ajan_sahibi` (→ `agent`), `yarisma_ajani` (→ `competitor`) |

**Anomaliler.** Script her ham tabloda anomaliyi gerçekten oluşturup sorguyla gösterir:

```
 haber_ham: var olmayan varlığa bağlı haber      | 3 | 1, 99
 fiyat_ham: aynı varlığın birden fazla adı       | 1 | Alfa Teknoloji | Alfa Teknoloji A.Ş.
 fiyat_ham: son fiyat silinince BETA adı kayboldu | beta_kalan_satir = 0
 varlik_ham: aynı borsanın birden fazla saat dilimi | 1 | America/New_York | US/Eastern
 model_ham: aynı sağlayıcının iki adı            | 2 | Open AI | OpenAI
 ajan_katilim: aynı ajanın iki sahibi            | 1 | 1 | 2
NOTICE: fiyat_ham: fiyatı olmayan GAMA eklenemedi: null value in column "timeframe" … violates not-null constraint
NOTICE: varlik_ham: varlığı olmayan sektör eklenemedi: null value in column "asset_id" … violates not-null constraint
```

Ayrıştırmadan sonra aynı hatalar şemanın kendisi tarafından engellenir. Örneğin var olmayan bir
hisseye bağlantı artık yabancı anahtar tarafından reddedilir:

```
NOTICE: news_asset (2, 99) reddedildi: insert or update on table "news_asset" violates
        foreign key constraint "news_asset_asset_id_fkey"
```

**Kayıpsız birleştirme kontrolü.** Ayrıştırılan tablolar ortak anahtar üzerinden birleştirildiğinde
ham tabloyu eksiksiz ve fazlasız geri vermelidir. Script bunu iki yönlü `EXCEPT` ile ölçer
(`fark` = birleştirmede olup hamda olmayan + hamda olup birleştirmede olmayan satır sayısı) ve fark
sıfır değilse hata verir:

```
    tablo    | fark | ham_satir
-------------+------+-----------
 HaberHam    |    0 |         2
 FiyatHam    |    0 |         3
 VarlikHam   |    0 |         2
 ModelHam    |    0 |         3
 AjanKatilim |    0 |         4
```

Karşılaştırma için `AjanKatilim` yanlış biçimde, `(competition_id, owner_user_id)` ve
`(owner_user_id, agent_id)` olarak da ayrıştırılır. Ortak alan `owner_user_id` hiçbir tarafta anahtar
olmadığından birleştirme, ham tabloda bulunmayan üç sahte satır üretir:

```
              uyari              | competition_id | owner_user_id | agent_id
---------------------------------+----------------+---------------+----------
 kayıplı ayrıştırma: sahte satır |              1 |             1 |        3
 kayıplı ayrıştırma: sahte satır |              2 |             1 |        3
 kayıplı ayrıştırma: sahte satır |              3 |             1 |        1
```

**BCNF ayrıştırmasının bedeli.** `AjanKatilim`'deki "bir yarışmaya kullanıcı başına tek ajan"
kuralı ayrıştırmadan sonra tek bir tablonun anahtarı olarak ifade edilemez. Bu kuralı
`competitor_check` tetikleyicisi korur (bkz. bölüm 6, `one_agent_per_user`).

**Bilerek bırakılan tekrarlar.** Şemanın bütünü için "tamamen BCNF" demek doğru olmaz:

- `portfolio.cash` gerçekleşmelerden ve temettülerden yeniden hesaplanabilir. Bakiye ve limit
  kontrolünü tek satır kilidiyle, hızlı ve yarış koşulsuz yapmak için saklanır; `trg_fill_apply`
  her gerçekleşmede günceller, kimse doğrudan yazmaz.
- `competition_asset`, oturumun hisse kümesini (`session_asset`) tekrar eder ve üzerine maskeyi
  ekler. Tutarlılığını `competition_asset_in_session` tetikleyicisi sağlar.
- `trade_review.pnl`, `competition.contaminated` ve `agent.owner_user_id`/`credential_id` ikilisi
  türetilebilir bilgi taşır; her biri bir tetikleyici (`trade_review_check`, `competitor_check`,
  `agent_credential_check`) ile tutarlı tutulur.

## 6 Tetikleyiciler ve kısıtlar

Veri bütünlüğünü sağlayan kuralların çoğu veritabanındadır: 43 `CHECK` kısıtı, birincil ve yabancı
anahtarlar, benzersizlik kısıtları ve 19 tetikleyici. `docs/report/sql/02_sample_queries.sql`
her kural için hatalı bir yazma dener ve aldığı hatayı gösterir; beklenen hata oluşmazsa script
durur. Aşağıdaki tablo bu scriptin çıktısıdır:

| Kural | Sonuç |
|---|---|
| Oturum saati geri alınamaz | `clock_moved_backwards` |
| Emir yalnızca oturum saatinde verilebilir | `order_time_mismatch` |
| Gerçekleşme gelecekte olamaz | `fill_time_invalid` |
| Dönemlik alış limiti (5000) aşılamaz | `period_limit_exceeded` |
| Eldekinden fazla satılamaz | `insufficient_position` |
| Gerçekleşme kaydı değiştirilemez / silinemez | `fill_is_immutable` |
| Verilmiş emrin miktarı değişmez | `order_immutable` |
| Gerçekleşmiş emir iptal edilemez | `invalid_order_transition` |
| Fiyat çubuğunda en yüksek < kapanış olamaz | `23514` CHECK `price_bar_check2` |
| Nakit eksiye düşemez | `23514` CHECK `portfolio_cash_check` |
| Ajan kararı saatten sonraki veriyi görmüş olamaz | `23514` CHECK `agent_decision_check` |
| Ajan kararı oturum saatinde kaydedilir | `decision_time_mismatch` |
| Değer anlık görüntüsü oturum saatinde alınır | `equity_time_mismatch` |
| Bir kullanıcı yarışmaya tek ajanla katılır | `one_agent_per_user` |
| Yarışmadaki ajanın modeli değiştirilemez | `agent_locked_in_competition` |
| Ajan, model sağlayıcısına ait anahtarı kullanır | `credential_provider_mismatch` |
| Ajan başkasının anahtarını kullanamaz | `credential_not_owned` |
| Yarışma yalnızca oturumundaki hisseyi maskeleyebilir | `competition_asset_not_in_session` |
| Aynı haber iki kez yüklenemez | `23505` UNIQUE `news_source_external_id_key` |

Tetikleyiciler `P0001` koduyla ve makinece okunabilir bir nedenle hata verir. API bu nedeni
`409 {"detail": {"reason": "…"}}` olarak döndürür, arayüz de kullanıcıya anlaşılır bir mesaj
gösterir (ör. `period_limit_exceeded` → "This order goes over the limit you set for the current period.").

Eşzamanlılık: `trg_order_limit_count` ve `trg_fill_apply` portföy satırını `FOR UPDATE` ile kilitler.
Aynı portföye aynı anda gelen iki emir sayaç kontrolünü birlikte geçemez; iki gerçekleşme bakiyeyi
birlikte eksiye düşüremez. Testlerde bu durumlar iki ayrı bağlantıyla denenmiştir.

## 7 Geleceği görme engeli

Geçmişe dönük bir simülasyonda en büyük risk, kullanıcının veya ajanın karar anında bilinmeyen bir
bilgiyi görmesidir. Bunu tek bir yerde değil, katmanlar hâlinde engelliyoruz:

1. **Zamana bağlı okuma.** Oturum adına yapılan bütün okumalar `bars_as_of`, `news_as_of`,
   `latest_price_as_of` fonksiyonlarından geçer. Çubuk ancak **bitiş** zamanı oturum saatinden önceyse
   döner; 4 Mart 21:00'de 4 Mart'ın günlük çubuğu görünür, 5 Mart'ınki görünmez.
2. **Saat yalnızca ileri gider** (`trg_session_clock_forward`). Geri sarmak, görülmüş fiyatlara göre
   işlem yapmayı mümkün kılardı.
3. **Emir ve gerçekleşme zamanı sunucunundur.** Emir oturum saatiyle damgalanır
   (`order_time_mismatch`), gerçekleşme emirden önce ya da saatten sonra olamaz
   (`fill_time_invalid`). Emir verildiği çubuğun değil, bir sonraki çubuğun açılışından gerçekleşir.
4. **Ajan kararlarının kanıtı.** Her ajan çağrısında modele gönderilen bağlamın özeti
   (`context_hash`) ve bağlamdaki en geç zaman (`context_max_ts`) saklanır; `CHECK (context_max_ts
   <= sim_time)` bu kaydın kendisinin geleceği görmediğini kanıtlar.
5. **Modelin kendi hafızası.** Bir dil modeli geçmişi eğitim verisinden hatırlayabilir. Arena iki önlem
   alır: anonim yarışmada semboller rastgele sırayla `TKR_01`, `TKR_02`… olarak maskelenir, şirket
   adları gizlenir, tarihler yerine "Day 12" gibi gün numaraları kullanılır ve fiyatlar oturum
   başlangıcındaki kapanışa göre 100'e endekslenir; modelin bilgi kesim tarihi oturum başlangıcından sonraysa yarışma
   `contaminated` olarak işaretlenir ve sıralamada gösterilir.
6. **Karne yorumu da aynı kurala tabidir.** `report_comment.as_of_sim` oturum saatine eşit olmalıdır
   (`comment_time_mismatch`); yorum yazılırken saat ilerlerse yorum kaydedilmez.
7. **Canlı hesapta da aynı ilke.** Canlı oturumun saati gerçek saati izler; emir verilirken saat
   "şimdi"ye getirilir. Emir, damgasından **sonra** gelen ilk canlı fiyattan (`live_quote.quoted_at
   >= placed_at_sim`) gerçekleşir; tıklamadan önce görülmüş bir fiyattan işlem yapılamaz.
   `live_quote` tablosundaki `trg_live_quote_forward` tetikleyicisi geç gelen eski bir fiyatın yenisinin
   üzerine yazılmasını engeller. Grafiğe yalnızca kapanmış dakikalar gönderilir; oluşmakta olan son
   mumu tarayıcı, zaten aldığı canlı fiyatlardan kendisi çizer.

Canlı hesabın kendi kuralları da şemadadır: `sim_session_main_is_live` kısıtı ana hesabın yalnızca
canlı bir oturum olabileceğini söyler; kısmi benzersiz indeks
`sim_session_one_open_main ON sim_session (owner_user_id) WHERE is_main AND status <> 'finished'`
kullanıcı başına tek bir açık hesap bırakır. "Baştan başla" eski hesabı kapatır (kayıt olarak kalır)
ve yenisini açar; iki sekme aynı anda hesap açmaya çalışırsa ikincisi bu indekse takılır ve sunucu
var olan hesabı döndürür.

## 8 Örnek sorgular

Sorgular `02_sample_queries.sql` içindeki senaryoda çalışır: iki hisse (RPRA, RPRB), 3–7 Mart 2025
arası beş günlük çubuk, üç haber, 4 Mart 21:00'de duran bir oturum. Script tek bir işlemin içindedir
ve sonunda `ROLLBACK` eder.

**Zamana bağlı okuma.** Tabloda RPRA için 5 çubuk varken oturum 2'sini görür; 5 ve 6 Mart'ta
yayımlanan haberler listede yoktur:

```sql
SELECT bar_start, bar_end, open, close FROM bars_as_of(:oturum, :rpra, '1d', 10);
```
```
       bar_start        |        bar_end         |   open   |  close
------------------------+------------------------+----------+----------
 2025-03-04 14:30:00+00 | 2025-03-04 21:00:00+00 | 102.0000 | 105.0000
 2025-03-03 14:30:00+00 | 2025-03-03 21:00:00+00 | 100.0000 | 102.0000
```
```
      published_at      |            headline
------------------------+---------------------------------
 2025-03-04 12:00:00+00 | Rapor Alfa yeni ürününü duyurdu
```

**Birleştirme.** Emirler, gerçekleşmeler ve hisse sembolleri:

```sql
SELECT o.id AS emir, a.symbol, o.side, o.quantity, o.status, f.filled_at_sim, f.price,
       round(f.price * f.quantity, 2) AS tutar
FROM trade_order o
JOIN asset a ON a.id = o.asset_id
LEFT JOIN fill f ON f.order_id = o.id
WHERE o.portfolio_id = :portfoy
ORDER BY o.placed_at_sim;
```
```
 emir | symbol | side | quantity | status |     filled_at_sim      |  price   |  tutar
------+--------+------+----------+--------+------------------------+----------+---------
    1 | RPRA   | buy  |  10.0000 | filled | 2025-03-05 14:30:00+00 | 106.0000 | 1060.00
    2 | RPRB   | buy  |  20.0000 | filled | 2025-03-06 14:30:00+00 |  49.0000 |  980.00
    3 | RPRA   | sell |   4.0000 | filled | 2025-03-07 14:30:00+00 | 104.0000 |  416.00
```

**Gruplama.** Hisse başına alınan ve satılan miktar (`GROUP BY` ve `FILTER`), birden fazla hisseyle
ilişkili haberler (`HAVING count(*) > 1`):

```
 symbol | emir_sayisi | alinan  | satilan | alis_tutari
--------+-------------+---------+---------+-------------
 RPRA   |           2 | 10.0000 |  4.0000 |     1060.00
 RPRB   |           1 | 20.0000 |       0 |      980.00

       headline        |  hisseler
-----------------------+------------
 Sektörde hareketlilik | RPRA, RPRB
```

**Görünüm ve hesaplanan değerler.** `position` görünümü ile oturum saatindeki piyasa değeri; nakit
10.000 − 1.060 − 980 + 416 = 8.376 olarak tetikleyici tarafından güncellenmiştir. Altındaki satır
`portfolio_scorecard` fonksiyonunun sonucudur:

```
 symbol | net_qty | avg_cost | son_fiyat | piyasa_degeri
--------+---------+----------+-----------+---------------
 RPRA   |  6.0000 | 106.0000 |  110.0000 |        660.00
 RPRB   | 20.0000 |  49.0000 |   52.0000 |       1040.00
```
```
 initial_cash |  cash   | market_value |  equity  | return_pct | max_drawdown_pct | orders_filled
--------------+---------+--------------+----------+------------+------------------+---------------
     10000.00 | 8376.00 |      1700.00 | 10076.00 |       0.76 |             0.20 |             3
```

**Yarışma sıralaması.** `competition_standing` görünümü, her turda kaydedilen değerlerden son değeri,
getiriyi ve pencere fonksiyonuyla (`max(...) OVER (PARTITION BY ... ORDER BY ...)`) en büyük düşüşü
hesaplar. Modelin bilgi kesim tarihi (2026-06-01) oturum başlangıcından (2025-03-03) sonra olduğu
için yarışma `contaminated` işaretlidir:

```
 yarismaci |  equity  | return_pct | max_drawdown_pct | trade_count | contaminated
-----------+----------+------------+------------------+-------------+--------------
 Momentum  | 10080.00 |       0.80 |             0.69 |           0 | t
 insan     |  9950.00 |      -0.50 |             1.00 |           0 | t
```

Scriptlerin tam çıktısı `docs/report/output/` klasöründedir.

## 9 Uygulama ekranları

Ana ekran Binance'in canlı verisiyle, diğerleri demo piyasasıyla çalışan uygulamadan alınmıştır.

![Ana ekran: hesabın toplam değeri ve parayı katlama hedefi, canlı fiyatlı coin listesi, son mumu her fiyatla güncellenen dakikalık grafik, dolar tutarıyla alım satım kutusu, eldeki coinler ve son işlemler.](img/trade.png)

![Zaman Makinesi: oturum denetimleri, alım (▲) ve satım (▼) işaretli mum grafik, emir formu, emirler, pozisyonlar ve oturum saatine kadarki haberler. Üst çubukta oturum saati ve dönem ilerlemesi.](img/time-machine.png)

![Portföy ve karne: özet sayılar (getiri ve aynı hisseleri alıp tutmanın getirisi), değer eğrisi, kural değerlendirmeleri, kapanan işlemler ve yapay zekâ koçu.](img/portfolio.png)

![Arena'da bir yarışma: anonim yarışma, sıralama ve insan katılımcının işlem masası.](img/competition.png)


## 10 Test ve doğrulama

| Kapsam | Araç | Sayı |
|---|---|---|
| Sunucu ve veritabanı | pytest, gerçek PostgreSQL | 371 test |
| İstemci | Vitest, Testing Library | 92 test |
| Rapor scriptleri | pytest (`tests/test_report_sql.py`) | 4 test |

- Sunucu testleri sahte veritabanı kullanmaz: her çalıştırmada test veritabanı sıfırdan kurulur ve
  bütün migration'lar uygulanır. Tetikleyicilerin her kuralı ayrı ayrı denenir; eşzamanlılık
  testleri iki bağlantıyla yarış koşulu oluşturur.
- `tests/test_report_sql.py` bu rapordaki iki SQL dosyasını migration'lar uygulanmış veritabanında
  çalıştırır: kayıpsız birleştirme kontrolünün her tabloda sıfır fark verdiğini, örnek sorguların
  iz bırakmadığını doğrular; ayrıca bir tetikleyici kapatıldığında scriptin hata verdiğini
  göstererek kontrollerin gerçekten çalıştığını sınar.
- API sözleşmesi (`contracts/openapi.json`) ve istemcinin tipleri koddan üretilir; GitHub Actions
  her değişiklikte ikisinin güncel olduğunu, testlerin ve üretim derlemesinin geçtiğini kontrol eder.
  Her değişiklik bir konu (issue), ayrı bir dal ve çekme isteği (pull request) üzerinden, CI
  geçtikten sonra birleştirilmiştir.
- Üretim yapısı (`docker-compose.prod.yml`) yerelde çalıştırılarak denenmiştir: HTTP'den HTTPS'e
  yönlendirme, oturum çerezinin `HttpOnly` ve `Secure` olması, başka kaynaktan gelen yazma ve
  WebSocket isteklerinin reddedilmesi, yedeğin alınıp boş bir veritabanına geri yüklenmesi.

## 11 Kurulum ve yayına alma

Yerel kurulum, veri yükleme, test ve sunucuya kurulum adımları depodaki `README.md` dosyasındadır.
Özetle: `docker compose up -d db`, `python -m app.migrate`, `python -m app.ingest demo`, ardından
sunucu ve istemci başlatılır. Sunucuda `docker compose -f docker-compose.prod.yml up -d --build`
yalnızca Caddy'yi dışarı açar; PostgreSQL ve uygulama sunucusu iç ağda kalır, sertifika otomatik
alınır. `deploy/backup.sh` günlük `pg_dump` yedeği alır ve son 14 yedeği tutar.

## 12 Sonuç ve sınırlar

Projede "karar anında bilinen" ilkesini uygulama katmanına bırakmak yerine veritabanının kendisine
taşıdık: zamana bağlı okuma fonksiyonları, ileri giden saat, değiştirilemeyen gerçekleşme defteri ve
ajan kararlarının saklanan kanıtı, API'yi atlayan bir yazma işleminde de geçerlidir. Normalizasyon
çalışması, açıklama bilgisinin kendi tablosuna taşındığı BCNF bir şema verdi; bilerek bıraktığımız
tekrarları ve BCNF ayrıştırmasının kaybettirdiği kuralı tetikleyicilerle koruduk.

Sınırlar: Binance akışı gerçek veriyle denenmiştir; fiyatlar dört ondalıkla saklandığı için birkaç
sentin altındaki coinler listeye alınmamıştır. Hisse senetleri için Alpaca entegrasyonu (veri
yükleme ve canlı akış) belgelenen API'ye göre yazılmış ve sahte cevaplarla test edilmiştir, gerçek
anahtarlarla denenmemiştir. Yapay zekâ ajanları ve karne yorumu kullanıcının kendi API
anahtarını gerektirir. Üretim yapısı yerelde denenmiş, gerçek bir alan adıyla sertifika alımı
denenmemiştir.
