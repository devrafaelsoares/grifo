from dataclasses import replace

from grifo.adapters.postgres.acts import PostgresActs
from grifo.adapters.postgres.chunks import PostgresChunks
from grifo.domain.chunking import Chunk
from tests.test_postgres_acts import make_act

MODEL = "intfloat/multilingual-e5-small"


def vector(x: float) -> list[float]:
    return [x] + [0.0] * 383


def test_acts_without_chunks_are_pending_until_chunked(db):
    PostgresActs(db).save([make_act("1"), make_act("2")])
    chunks = PostgresChunks(db)

    pending = chunks.acts_to_chunk(limit=10)
    chunks.replace(pending[0][0], pending[0][1].content_hash, [Chunk(0, "texto", "ctx")])

    assert [a.inlabs_id for _, a in pending] == ["1", "2"]
    assert [a.inlabs_id for _, a in chunks.acts_to_chunk(limit=10)] == ["2"]


def test_act_whose_content_changed_is_pending_again(db):
    acts = PostgresActs(db)
    acts.save([make_act("1")])
    chunks = PostgresChunks(db)
    act_id, act = chunks.acts_to_chunk(limit=10)[0]
    chunks.replace(act_id, act.content_hash, [Chunk(0, "texto", "ctx")])

    acts.save([replace(make_act("1"), body="retificado", content_hash="h2")])

    assert [a.body for _, a in chunks.acts_to_chunk(limit=10)] == ["retificado"]


def test_replace_swaps_old_chunks_for_new_ones(db):
    PostgresActs(db).save([make_act("1")])
    chunks = PostgresChunks(db)
    act_id, act = chunks.acts_to_chunk(limit=10)[0]
    chunks.replace(act_id, act.content_hash, [Chunk(0, "a", "ctx"), Chunk(1, "b", "ctx")])

    chunks.replace(act_id, "h2", [Chunk(0, "novo", "ctx")])

    assert db.execute("SELECT text FROM chunks").fetchall() == [("novo",)]


def test_embeddings_fill_pending_chunks(db):
    PostgresActs(db).save([make_act("1")])
    chunks = PostgresChunks(db)
    act_id, act = chunks.acts_to_chunk(limit=10)[0]
    chunks.replace(act_id, act.content_hash, [Chunk(0, "a", "ctx"), Chunk(1, "b", "ctx")])

    pending = chunks.chunks_to_embed(MODEL, limit=10)
    chunks.set_embeddings(MODEL, [(pending[0][0], vector(1.0))])

    assert [text for _, text in pending] == ["ctx\n\na", "ctx\n\nb"]
    assert [text for _, text in chunks.chunks_to_embed(MODEL, limit=10)] == ["ctx\n\nb"]
    # another model keeps its own vectors: both chunks are still pending for it
    assert len(chunks.chunks_to_embed("BAAI/bge-m3", limit=10)) == 2


def test_each_model_gets_its_own_vector_index(db):
    chunks = PostgresChunks(db)

    chunks.ensure_vector_index(MODEL, dimensions=384)
    chunks.ensure_vector_index(MODEL, dimensions=384)  # idempotent

    indexes = db.execute(
        "SELECT indexdef FROM pg_indexes"
        " WHERE tablename = 'chunk_embeddings' AND indexdef LIKE '%hnsw%'"
    ).fetchall()
    assert len(indexes) == 1
    assert "halfvec(384)" in indexes[0][0]


def test_replace_many_swaps_the_chunks_of_several_acts_at_once(db):
    PostgresActs(db).save([make_act("1"), make_act("2"), make_act("3")])
    chunks = PostgresChunks(db)
    (id1, a1), (id2, a2), (id3, a3) = chunks.acts_to_chunk(limit=10)
    chunks.replace(id3, a3.content_hash, [Chunk(0, "intocado", "ctx")])

    chunks.replace_many(
        [
            (id1, a1.content_hash, [Chunk(0, "um", "ctx")]),
            (id2, a2.content_hash, [Chunk(0, "dois-a", "ctx"), Chunk(1, "dois-b", "ctx")]),
        ]
    )

    texts = db.execute("SELECT text FROM chunks ORDER BY act_id, ordinal").fetchall()
    assert texts == [("um",), ("dois-a",), ("dois-b",), ("intocado",)]
    assert chunks.acts_to_chunk(limit=10) == []


def test_acts_to_contextualize_are_the_days_multi_chunk_acts_still_without_llm_context(db):
    from datetime import date

    PostgresActs(db).save(
        [make_act("1"), make_act("2"), replace(make_act("3"), day=date(2026, 12, 10))]
    )
    chunks = PostgresChunks(db)
    (id1, a1), (id2, a2), (id3, a3) = sorted(chunks.acts_to_chunk(limit=10), key=lambda x: x[0])
    two = [Chunk(0, "a", "ctx"), Chunk(1, "b", "ctx")]
    chunks.replace_many([(id1, a1.content_hash, two), (id2, a2.content_hash, two[:1])])
    chunks.replace_many([(id3, a3.content_hash, two)])

    pending = chunks.acts_to_contextualize(date(2026, 12, 11), limit=10)

    assert [(act_id, act.inlabs_id, [t for _, t in parts]) for act_id, act, parts in pending] == [
        (id1, "1", ["a", "b"])
    ]


def test_set_contexts_appends_the_llm_context_and_drops_stale_vectors(db):
    from datetime import date

    PostgresActs(db).save([make_act("1")])
    chunks = PostgresChunks(db)
    act_id, act = chunks.acts_to_chunk(limit=10)[0]
    chunks.replace(act_id, act.content_hash, [Chunk(0, "a", "Portaria"), Chunk(1, "b", "Portaria")])
    (c1, _), (c2, _) = chunks.chunks_to_embed(MODEL, limit=10)
    chunks.set_embeddings(MODEL, [(c1, vector(1.0)), (c2, vector(1.0))])

    chunks.set_contexts([(c1, "Abre o concurso."), (c2, "Lista as vagas.")])

    rows = db.execute("SELECT context, context_source FROM chunks ORDER BY id").fetchall()
    assert rows == [
        ("Portaria\nAbre o concurso.", "llm"),
        ("Portaria\nLista as vagas.", "llm"),
    ]
    assert [t for _, t in chunks.chunks_to_embed(MODEL, limit=10)] == [
        "Portaria\nAbre o concurso.\n\na",
        "Portaria\nLista as vagas.\n\nb",
    ]
    assert chunks.acts_to_contextualize(date(2026, 12, 11), limit=10) == []
