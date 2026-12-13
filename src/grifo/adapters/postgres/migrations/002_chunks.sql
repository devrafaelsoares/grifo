-- One row per chunk of an act: the unit that is embedded, BM25-indexed and searched.
CREATE TABLE chunks (
    id             bigserial PRIMARY KEY,
    act_id         bigint NOT NULL REFERENCES acts(id) ON DELETE CASCADE,
    act_hash       text NOT NULL,  -- acts.content_hash when chunked: a different hash means redo
    ordinal        int  NOT NULL,
    text           text NOT NULL,
    context        text NOT NULL,  -- metadata header, later + LLM context (contextual retrieval)
    context_source text NOT NULL DEFAULT 'metadata',
    -- copied from acts so filters run inside the indexes, without a JOIN
    day            date NOT NULL,
    section        text NOT NULL,
    root_organ     text NOT NULL,
    act_type       text NOT NULL,
    UNIQUE (act_id, ordinal)
);
CREATE INDEX chunks_day ON chunks (day);
CREATE INDEX chunks_newest ON chunks (day DESC, id);
CREATE INDEX chunks_bm25 ON chunks USING paradedb (
    id,
    (context::pdb.simple('stemmer=portuguese', 'ascii_folding=true')),
    (text::pdb.simple('stemmer=portuguese', 'ascii_folding=true')),
    day,
    (section::pdb.literal),
    (root_organ::pdb.literal),
    (act_type::pdb.literal)
);

-- Vectors live apart from chunks, one row per (chunk, model): the embedding model is a setting
-- (small on a weak CPU, bge-m3 on a GPU) and two models can coexist for evaluation.
-- Each model gets its own HNSW index, created by the app for that model's dimensions.
CREATE TABLE chunk_embeddings (
    chunk_id  bigint  NOT NULL REFERENCES chunks(id) ON DELETE CASCADE,
    model     text    NOT NULL,
    embedding halfvec NOT NULL,  -- half precision: half the size, no measurable loss
    PRIMARY KEY (chunk_id, model)
);
