# Sunum notları

Süre 5 dakika, ardından 2 dakika soru. `sunum.pdf` tam ekran açılır, yanındaki terminalde `./demo.sh` çalışır.
Demo 5–10. slaytlarda ilerler: slayt değişince Enter.

**Başlamadan önce**

1. Docker'ı açın, `docs/sunum/demo.sh --hepsi` ile bir kez prova edin (yaklaşık 5 saniye).
2. Terminal yazısını büyütün (Cmd +). `./demo.sh`'ı başlatıp ilk Enter'da bekletin.
3. Ara Rapor 1, Ara Rapor 2, Final Raporu ve GitHub sayfasını sekmelerde açık tutun; göstermek zorunlu.
4. Demo internetsiz çalışır. Uygulamadaki canlı fiyatlar için Binance'e erişim gerekir; bazı ağlar kapatıyor.

| Slayt | Süre | Ne söylenecek |
|---|---|---|
| 1 Kapak | 10 sn | Adlar, proje adı. |
| 2 Proje | 30 sn | Kullanıcıya 10.000 dolar sanal para veriliyor, amaç katlamak. Bugün veritabanı tarafını anlatacağız. |
| 3 Tablolar | 35 sn | Kullanıcı oturum açar, oturumun portföyü vardır, portföy emir verir, emir gerçekleşir. `order_id` benzersiz: bir emir iki kez gerçekleşemez. |
| 4 Normalizasyon | 30 sn | Tek hücrede liste 1NF'yi bozuyordu. Ara tabloya aldık, yabancı anahtar olmayan hisseyi reddediyor. |
| 5 Kurallar | 30 sn | **Demo.** Üç yanlış yazma, üç hata. Kural uygulamada değil veritabanında. |
| 6 Transaction | 45 sn | **Demo, iki adım.** Önce başarılı alış. Sonra parası yetmeyen alış: `COMMIT` yazıyoruz ama `ROLLBACK` dönüyor, emir sayısı değişmiyor. |
| 7 DML | 30 sn | **Demo, iki adım.** Emir ekle ve iptal et; haber ekle ve sil. |
| 8 Sorgu | 35 sn | **Demo, iki adım.** `JOIN` zincirini okuyun, sonra `HAVING`'in Can'ı neden elediğini söyleyin. |
| 9 View ve yordam | 25 sn | **Demo, iki adım.** Sıralama, sıfırlama, yine sıralama: Can 5.'likten 4.'lüğe çıkıyor. |
| 10 Gelecek | 20 sn | **Demo.** Tabloda 522 gün var, oturum 381'ini görüyor. |
| 11 Kapanış | 10 sn | Raporlar ve GitHub bağlantısı. |

Süre daralırsa 7. veya 10. slaytın demosunu atlayın: `demo.sh` içindeki `SLAYTLAR` satırından numarasını silmek yeterli.

## Gelebilecek sorular

- **Neden PostgreSQL?** Yönerge ilişkisel bir VTYS istiyor. `CHECK`, tetikleyici, kısmi indeks ve tablo bölümleme desteği işimize yaradı. Ara Rapor 2'de aynı şemayı SQL Server'a da uyarladık.
- **Nakit zaten işlemlerden hesaplanabiliyor, neden saklıyorsunuz?** Bakiye kontrolünü tek satır okuyarak yapmak için. Bilinçli bir tekrar; değeri yalnızca tetikleyiciler günceller.
- **View ile tablo farkı?** View veri tutmaz, her okunduğunda sorgusu çalışır. Bu yüzden fiyat değişince sıralama da değişir.
- **Yordam ile fonksiyon farkı?** Yordam `CALL` ile çağrılır ve iş yapar; fonksiyon değer döndürür ve `SELECT` içinde kullanılır. `bars_as_of` fonksiyon, `reset_main_account` yordam.
- **`WHERE` ile `HAVING` farkı?** `WHERE` satırları gruplamadan önce, `HAVING` grupları sonra eler. "5'ten fazla işlem" bir grup koşulu olduğu için `HAVING`.
- **Aynı anda iki alış gelirse?** Tetikleyici portföy satırını `FOR UPDATE` ile kilitler; ikincisi bekler ve güncel nakdi görür.
- **`ROLLBACK`'ten sonra emir numarası neden atlıyor?** Kimlik sayaçları (sequence) geri alınmaz; numara boş kalır, veri tutarlıdır.
- **İndeks var mı?** Örneğin bekleyen emirler için kısmi indeks: `WHERE status = 'pending'`. Fiyat tablosu ayrıca yıllara göre bölümlü.

Soru sırasında serbest sorgu için: `./demo.sh --psql`
