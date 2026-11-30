-- Model catalog. Only models whose knowledge cutoff is published by the provider are listed;
-- the cutoff drives the competition `contaminated` flag. Month-only cutoffs use the 1st.

-- Source: https://platform.claude.com/docs/en/about-claude/models/overview (reliable knowledge cutoff: Jun 2026)
INSERT INTO llm_model (provider_id, model_code, knowledge_cutoff)
SELECT p.id, m.code, m.cutoff::date
FROM llm_provider p
CROSS JOIN (VALUES ('claude-fable-5-2', '2026-06-01'), ('claude-opus-5-5', '2026-06-01'),
                   ('claude-sonnet-5-5', '2026-06-01'), ('claude-haiku-5-5', '2026-06-01')) AS m (code, cutoff)
WHERE p.name = 'Anthropic';

-- Source: https://developers.openai.com/api/docs/models
INSERT INTO llm_model (provider_id, model_code, knowledge_cutoff)
SELECT p.id, m.code, m.cutoff::date
FROM llm_provider p
CROSS JOIN (VALUES ('gpt-6.2-astra', '2026-05-18'), ('gpt-6.2-sol', '2026-06-01'),
                   ('gpt-6.1-terra', '2026-06-01'), ('gpt-6-luna', '2026-05-18')) AS m (code, cutoff)
WHERE p.name = 'OpenAI';

-- Google: the Gemini model pages do not publish knowledge cutoffs, so no Gemini model is listed yet.
