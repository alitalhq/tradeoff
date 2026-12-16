-- En aktif yatırımcılar: 5'ten fazla işlemi gerçekleşen kullanıcılar, hacme göre sıralı
SELECT u.display_name                       AS yatirimci,
       count(f.id)                          AS islem_sayisi,
       round(sum(f.price * f.quantity), 2)  AS toplam_hacim,
       round(avg(f.price * f.quantity), 2)  AS ortalama_islem,
       round(max(f.price * f.quantity), 2)  AS en_buyuk_islem
FROM app_user u
JOIN portfolio p   ON p.user_id = u.id
JOIN trade_order o ON o.portfolio_id = p.id
JOIN fill f        ON f.order_id = o.id
GROUP BY u.id, u.display_name
HAVING count(f.id) > 5
ORDER BY toplam_hacim DESC;
