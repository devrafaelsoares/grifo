-- One row per LLM call: what it cost in tokens, for the daily budget and for cost reports.
CREATE TABLE llm_calls (
    id            bigserial PRIMARY KEY,
    at            timestamptz NOT NULL DEFAULT now(),
    model         text NOT NULL,
    purpose       text NOT NULL,  -- judge, later contextualizer
    input_tokens  int  NOT NULL,
    output_tokens int  NOT NULL
);
CREATE INDEX llm_calls_at ON llm_calls (at);
