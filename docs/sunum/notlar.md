# Sunum notları

Süre 5 dakika, ardından 2 dakika soru. `sunum.pdf` tam ekran açılır, yanındaki terminalde `./demo.sh` çalışır.
Demo 5–10. ve 12. slaytlarda ilerler: slayt değişince Enter.

**Başlamadan önce**

1. Docker'ı açın, `docs/sunum/demo.sh --hepsi` ile bir kez prova edin (yaklaşık 5 saniye).
2. Terminal yazısını büyütün (Cmd +). `./demo.sh`'ı başlatıp ilk Enter'da bekletin.
3. Ara Rapor 1, Ara Rapor 2, Final Raporu ve GitHub sayfasını sekmelerde açık tutun; göstermek zorunlu.
4. Demo internetsiz çalışır. Uygulamadaki canlı fiyatlar için Binance'e erişim gerekir; bazı ağlar kapatıyor.

| Slayt | Süre | Ne söylenecek |
|---|---|---|
| 1 Kapak | 10 sn | Adlar, proje adı. |
| 2 Proje | 20 sn | Herkes 10.000 dolar sanal parayla başlıyor, fiyatlar gerçek. Hedef parayı ikiye katlamak. |
| 3 Tablolar | 30 sn | Ayşe 20 adet GAMA alıyor. Kullanıcı, oturum, portföy, emir, gerçekleşme: bir alış bu beş tablodan geçiyor. Renkler tablo gruplarını gösteriyor, sonraki slaytlarda da aynı. |
| 4 Normalizasyon | 25 sn | Haberin hisseleri tek hücrede listeydi. Ara tabloya aldık, her bağlantı ayrı satır oldu. |
| 5 Kurallar | 30 sn | **Demo.** Üç yanlış yazma deniyoruz, veritabanı üçünü de reddediyor. |
| 6 Transaction | 40 sn | **Demo, iki adım.** 20 adet alış tamamlanıyor. 5.000 adede para yetmiyor, emir de geri alınıyor. |
| 7 DML | 25 sn | **Demo, iki adım.** Emir ver, vazgeç. Haber ekle, sil; bağlantılar da gidiyor. |
| 8 Sorgu | 25 sn | **Demo.** Dört tabloyu birleştirip hacmi topluyoruz. Can hacimde ikinci ama 5 işlemi var, `HAVING` eliyor. |
| 9 View ve yordam | 25 sn | **Demo, iki adım.** Can sonuncu, hesabını sıfırlıyor, 4. sıraya çıkıyor. |
| 10 Geçmiş | 15 sn | **Demo.** Tabloda 522 gün var, Ayşe 381'ini görüyor. |
| 11 Ajan | 20 sn | Ajan da Ayşe gibi yalnızca o güne kadarki veriyi görüyor. Kararı gerekçesiyle kaydediliyor, emri aynı tabloya giriyor. |
| 12 Yarışma | 25 sn | **Demo.** Yarışma ekranının ve sorgusunun nasıl çalıştığını örnek veriyle gösteriyoruz. Momentum önde. |
| 13 Kapanış | 10 sn | Raporlar ve GitHub bağlantısı. |

Süre daralırsa 7. veya 10. slaytın demosunu atlayın: `demo.sh` içindeki `SLAYTLAR` satırından numarasını silmek yeterli.

## Gelebilecek sorular

- **Ajanları gerçekten çalıştırdınız mı?** Uygulama kullanıcının API anahtarıyla ajan çalıştırabiliyor. Slayttaki yarışma örnek veri; kararları ve sonuçları biz girdik.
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
