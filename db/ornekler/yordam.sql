-- Saklı yordam: Can (kullanıcı 4) hesabını sıfırlıyor; eski hesap kapanır, 10.000 dolarlık yenisi açılır
CALL reset_main_account(4);

SELECT s.id AS hesap, s.status AS durum, s.initial_cash AS baslangic, p.cash AS nakit
FROM sim_session s JOIN portfolio p ON p.session_id = s.id
WHERE s.owner_user_id = 4 AND s.is_main
ORDER BY s.id;
