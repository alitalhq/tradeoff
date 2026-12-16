-- Yarışmada ajanlar: karar sayısı, kullanılan token ve sonuç (en az 4 emir veren ajanlar)
SELECT ag.name                                     AS ajan,
       m.model_code                                AS model,
       count(d.id)                                 AS karar,
       sum(o.emir)                                 AS emir,
       sum(d.prompt_tokens + d.completion_tokens)  AS toplam_token,
       min(st.return_pct)                          AS getiri_yuzde
FROM competitor c
JOIN agent ag                ON ag.id = c.agent_id
JOIN llm_model m             ON m.id = ag.model_id
JOIN agent_decision d        ON d.competitor_id = c.id
JOIN competition_standing st ON st.competitor_id = c.id
-- emirler önce sayılır ki token toplamı çoğalmasın
LEFT JOIN (SELECT decision_id, count(*) AS emir
           FROM trade_order GROUP BY decision_id) o ON o.decision_id = d.id
GROUP BY c.id, ag.name, m.model_code
HAVING sum(o.emir) >= 4
ORDER BY getiri_yuzde DESC;
