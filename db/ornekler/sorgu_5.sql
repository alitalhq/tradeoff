-- Karne: en az 3 işlem kapatan yatırımcıların kâr/zarar özeti
SELECT u.display_name                                                    AS yatirimci,
       count(*)                                                          AS kapanan_islem,
       count(*) FILTER (WHERE r.pnl > 0)                                 AS karli,
       round(100.0 * count(*) FILTER (WHERE r.pnl > 0) / count(*), 0)    AS kazanma_yuzde,
       sum(r.pnl)                                                        AS net_kar,
       max(r.pnl)                                                        AS en_iyi,
       min(r.pnl)                                                        AS en_kotu,
       string_agg(DISTINCT a.symbol, ', ' ORDER BY a.symbol)             AS hisseler
FROM trade_review r
JOIN portfolio p ON p.id = r.portfolio_id
JOIN app_user u  ON u.id = p.user_id
JOIN asset a     ON a.id = r.asset_id
WHERE r.review_type = 'rule'
GROUP BY u.id, u.display_name
HAVING count(*) >= 3
ORDER BY net_kar DESC;
