-- Deniz kayıt oluyor: parolanın kendisi değil, özeti saklanır
INSERT INTO app_user (email, password_hash, display_name)
VALUES ('deniz@example.com', '$argon2id$ornek-ozet', 'Deniz Aydın')
RETURNING id, email, display_name;

-- Aynı e-postayla ikinci kayıt
INSERT INTO app_user (email, password_hash, display_name)
VALUES ('deniz@example.com', '$argon2id$ornek-ozet', 'Başka Biri');
