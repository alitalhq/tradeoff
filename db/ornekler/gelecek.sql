-- Aynı tablo, iki bakış: Ayşe'nin oturum saati Haziran 2025'te durduğu için sonrasını göremez
SELECT s.sim_time::date                                                 AS oturum_saati,
       (SELECT count(*) FROM price_bar b
        WHERE b.asset_id = a.id AND b.timeframe = '1d')                 AS tablodaki_gun,
       (SELECT count(*) FROM bars_as_of(s.id, a.id, '1d', 10000))       AS gorebildigi_gun,
       (SELECT max(bar_end)::date FROM bars_as_of(s.id, a.id, '1d', 1)) AS gordugu_son_gun
FROM sim_session s CROSS JOIN asset a
WHERE s.id = 1 AND a.symbol = 'ALFA';
