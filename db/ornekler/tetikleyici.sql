-- Kuralları veritabanı koruyor: gerçekleşmiş işlem değiştirilemez, saat geri alınamaz, nakit eksiye düşemez
UPDATE fill SET price = 1 WHERE id = 1;
UPDATE sim_session SET sim_time = sim_time - interval '1 day' WHERE id = 1;
UPDATE portfolio SET cash = -1 WHERE id = 1;
