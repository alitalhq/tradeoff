-- View: açık hesapların sıralaması (nakit + eldeki coinlerin güncel değeri)
SELECT rank() OVER (ORDER BY equity DESC)              AS sira,
       display_name                                    AS yatirimci,
       round(equity, 2)                                AS hesap_degeri,
       round((equity / initial_cash - 1) * 100, 2)     AS getiri_yuzde
FROM account_leaderboard
ORDER BY equity DESC;
