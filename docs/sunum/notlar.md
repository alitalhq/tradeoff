# Sunum notları

Süre 5 dakika, ardından 2 dakika soru. Önce 1,5 dakikalık bir giriş: neden yaptık, yapay zekâ ne kadar iyi.
Sonra tek bir hikâye: Deniz kayıt oluyor, alıyor, satıyor.
Her slaytta solda Deniz'in ekranı, sağda o anda veritabanında değişen satırlar var. Sarı hücre, yeni değişen değer.

## Başlamadan önce

1. Docker'ı açın. `docs/sunum/demo.sh --hepsi` ile bir kez prova edin.
2. `docs/sunum/demo.sh`'ı başlatıp ilk Enter'da bekletin, terminal yazısını büyütün (Cmd +).
3. Ara Rapor 1, Ara Rapor 2, Final Raporu ve GitHub sayfası sekmelerde açık olsun; göstermek zorunlu.

Demo 7-13. ve 15. slaytlarda ilerler: slaytı anlatın, terminale geçip Enter'a basın, aynı satırların gerçekten oluştuğunu gösterin.
Demo internetsiz çalışır; fiyatları betik yazar.

## Ne söyleyeceğiz

Parantez içindeki süreler yaklaşıktır. Doğal bir bölüşme: 1-10 bir kişi, 11-17 diğer kişi.

**1. Kapak (10 sn).** "Projemiz Tradeoff, sanal parayla alım satım yapılan bir uygulama."

**2. Neden çekiniyoruz (25 sn).** Slaytta yalnızca soru ve iki ayda %30 düşen bir hisse var; gerisini siz anlatın. "Çoğumuz borsaya girmekten çekiniyoruz: para kaybetmekten korkuyoruz, nereden başlayacağımızı bilmiyoruz, her hata gerçek paraya mal oluyor."

**3. Risksiz alan (20 sn).** "Tradeoff'ta herkes 10.000 dolar sanal parayla başlıyor. Fiyatlar gerçek, saniyede bir güncelleniyor; para sahte. Kaybedersen sadece öğrenirsin. İstersen geçmiş bir tarihe dönüp o günü yeniden oynayabilirsin."

**4. Yapay zekâ ne kadar iyi (30 sn).** "Üç modeli aynı 3 aylık dönemde yarıştırdık. Hisse adları, tarihler ve fiyat seviyeleri gizliydi; hiçbiri hangi şirketi aldığını bilmiyordu. Gemini yüzde 16, Claude yüzde 10, ChatGPT yüzde 6,6 kazandı. Ama altı hisseyi eşit alıp hiçbir şey yapmasaydık yüzde 15,5 kazanırdık. Sadece biri, o da az farkla, beklemeyi geçti."

**5. İnsana ne katar (25 sn).** "Asıl değer al-sat sinyali değil, gerekçe. Bu Claude'un bir kararı, veritabanında durduğu gibi: aldığı hissenin notu düşürülmüş, alma sebebi kalmamış, satıyor. Emir aynı `trade_order` tablosuna, kararın numarasıyla giriyor. Model bir de kendine ders yazıyor. Bir insan bunu okuyup kendi kararını verebilir. Şimdi bu tabloları Deniz üzerinden gösterelim."

**6. Deniz (20 sn).** "Deniz adında bir kullanıcıyı takip edeceğiz. Kayıt olacak, 10.000 dolar sanal para alacak, alıp satacak. Her adımda arka planda hangi tabloya ne yazıldığını göstereceğiz."

**7. Kayıt (25 sn, demo).** "Kayıt ol'a basınca `app_user` tablosuna bir satır ekleniyor. Parolanın kendisini değil özetini saklıyoruz. Aynı e-postayla ikinci kayıt gelirse UNIQUE kısıtı reddediyor."

**8. Hesap (25 sn, demo).** "Sonra hesabı açılıyor. Bunu bir saklı yordam yapıyor: önce oturumu, sonra portföyü oluşturuyor. Portföyde 10.000 dolar var."

**9. Alış emri (20 sn, demo).** "Deniz 500 AVAX almak istiyor. Önce sadece emir yazılıyor, durumu pending. Nakit daha değişmedi, çünkü alış henüz olmadı."

**10. Gerçekleşme (40 sn, demo).** "Yeni fiyat geliyor: 6 dolar. `fill` tablosuna bir satır ekliyoruz, gerisini tetikleyici yapıyor: nakdi 7.000'e düşürüyor, emri filled yapıyor. Hepsi tek transaction, yarım kalamaz."

**11. Para yetmezse (30 sn, demo).** "Bu sefer 5.000 adet istiyor, 30.000 dolar lazım. Nakit eksiye düşeceği için CHECK kısıtı hata veriyor, ROLLBACK yapılıyor. Nakit aynı kalıyor, emir reddedildi olarak işaretleniyor."

**12. Satış (25 sn, demo).** "Fiyat 7,20 oldu, satıyor. Aynı tablolar, aynı tetikleyici, bu sefer nakit artıyor. 600 dolar kâr etti."

**13. Sıralama (20 sn, demo).** "Sıralama ekranı bir view'dan okuyor. View veri saklamıyor, nakit ile coinlerin değerini her seferinde hesaplıyor. Deniz birinci oldu."

**14. Tablolar (25 sn).** "Deniz'in geçtiği tablolar bunlar. Emirde coinin adını değil numarasını tutuyoruz, ad tek yerde duruyor. Ara Rapor 1'de yaptığımız normalizasyonun sonucu bu. Toplam 32 tablo var."

**15. Sorgu (25 sn, demo).** "Bu tabloları birleştirip en aktif kullanıcıları bulabiliyoruz. Can hacimde ikinci ama yalnızca 5 işlemi olduğu için HAVING onu eliyor."

**16. Ajanlar (25 sn).** "Girişteki yarışmanın veritabanı tarafı bu. Ajan fiyatı okuyor, modele soruyor, gerekçesini `agent_decision`'a yazıyor, emri Deniz'le aynı `trade_order` tablosuna giriyor. Her turdaki hesap değeri `competitor_equity`'de; çizgiler o tablodan."

**17. Kapanış (10 sn).** Raporları ve GitHub sayfasını gösterin.

Süre yetmezse 11. ve 15. slaytların demosu atlanabilir (`demo.sh` içindeki `SLAYTLAR` satırından silin). Diğer adımlar birbirine bağlıdır.

Hoca rapordaki sorguları görmek isterse: `docs/sunum/demo.sh --rapor` (5 DML, 5 sorgu, transaction, view, yordam).

## Gelebilecek sorular

- **Ajanları gerçekten çalıştırdınız mı?** Evet, canlı sitede (yarışma #2). Normalde ajan kullanıcının API anahtarıyla çalışıyor. Bu yarışmada API yerine her turun promptu modele elle verildi: ChatGPT (6.1 Sol, medium) ve Gemini (Neon 4, low) sohbet uygulamasına yapıştırıldı, Claude Opus 5.5 kararlarını bir Claude Code oturumunda verdi. Emirleri, fiyatları ve hesap değerini uygulamanın kendi kodu işledi. Claude'un kararları aynı veriyle yapılan ilk, kör koşudan aynen alındı (sonuç kuruşu kuruşuna aynı: 11.000,88 $). Yarışma süresi 5 dakika değil, yaklaşık yarım saat sürdü.
- **Yarışmada neden “contaminated” yazıyor?** Modellerin bilgi kesim tarihi 2025'ten sonra, yani teoride o dönemi bilebilirler. Veriler kurgusal ve isimler gizli olduğu için sonuca etkisi yok; sistem bunu dürüstçe işaretliyor.
- **Örnek veride de bir yarışma vardı?** `ornek_veri.sql`'deki yarışma (Momentum %34,26) gösterim için girilmiş örnek veri; rapordaki 4. sorgu onun üzerinde çalışıyor.
- **Ajan geleceği nasıl göremiyor?** Fiyat ve haberi `bars_as_of` ve `news_as_of` fonksiyonlarından okuyor, ikisi de oturum saatinde kesiyor.
- **Neden PostgreSQL?** Yönerge ilişkisel bir VTYS istiyor. `CHECK`, tetikleyici, kısmi indeks ve tablo bölümleme desteği işimize yaradı. Ara Rapor 2'de aynı şemayı SQL Server'a da uyarladık.
- **Nakit zaten işlemlerden hesaplanabiliyor, neden saklıyorsunuz?** Bakiye kontrolünü tek satır okuyarak yapmak için. Bilinçli bir tekrar; değeri yalnızca tetikleyiciler günceller.
- **View ile tablo farkı?** View veri tutmaz, her okunduğunda sorgusu çalışır. Bu yüzden fiyat değişince sıralama da değişir.
- **Yordam ile fonksiyon farkı?** Yordam `CALL` ile çağrılır ve iş yapar; fonksiyon değer döndürür ve `SELECT` içinde kullanılır. `bars_as_of` fonksiyon, `reset_main_account` yordam.
- **`WHERE` ile `HAVING` farkı?** `WHERE` satırları gruplamadan önce, `HAVING` grupları sonra eler. "5'ten fazla işlem" bir grup koşulu olduğu için `HAVING`.
- **Aynı anda iki alış gelirse?** Tetikleyici portföy satırını `FOR UPDATE` ile kilitler; ikincisi bekler ve güncel nakdi görür.
- **`ROLLBACK`'ten sonra emir numarası neden atlıyor?** Kimlik sayaçları (sequence) geri alınmaz; numara boş kalır, veri tutarlıdır.
- **İndeks var mı?** Örneğin bekleyen emirler için kısmi indeks: `WHERE status = 'pending'`. Fiyat tablosu ayrıca yıllara göre bölümlü.

Soru sırasında serbest sorgu için: `./demo.sh --psql`
