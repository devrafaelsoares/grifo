CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_search;

CREATE TABLE acts (
    id           bigserial PRIMARY KEY,
    inlabs_id    text NOT NULL UNIQUE,  -- idempotency key
    materia_id   text NOT NULL,
    day          date NOT NULL,
    section      text NOT NULL,         -- DO1, DO2, DO3, DO1E...
    organ        text NOT NULL,
    root_organ   text NOT NULL,
    act_type     text NOT NULL,
    title        text NOT NULL,
    abstract     text NOT NULL,
    body         text NOT NULL,
    body_html    text NOT NULL,
    page         int  NOT NULL,
    url          text NOT NULL,
    content_hash text NOT NULL,         -- sha256 of the source XML: detects corrections
    collected_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX acts_day ON acts (day);
CREATE INDEX acts_root_organ_type ON acts (root_organ, act_type);
