-- Input tokens Gemini served from its implicit cache (billed at a discount), to measure hit rate.
ALTER TABLE llm_calls ADD COLUMN cached_tokens int NOT NULL DEFAULT 0;
