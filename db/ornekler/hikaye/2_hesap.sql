-- Hesap açılıyor: yordam oturumu ve portföyü birlikte oluşturur
CALL open_main_account(6);

SELECT s.id AS oturum, s.mode, s.status, p.id AS portfoy, p.cash AS nakit
FROM sim_session s JOIN portfolio p ON p.session_id = s.id
WHERE s.owner_user_id = 6;
