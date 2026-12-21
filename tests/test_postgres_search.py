from dataclasses import replace
from datetime import date

from grifo.adapters.postgres.acts import PostgresActs
from grifo.adapters.postgres.chunks import PostgresChunks
from grifo.adapters.postgres.search import PostgresSearch
from grifo.domain.chunking import Chunk
from tests.test_postgres_acts import make_act

MODEL = "test-model"


def index(db, acts_with_chunks):
    """Store acts, one chunk each, with the given 3-d vector."""
    PostgresActs(db).save([act for act, _, _ in acts_with_chunks])
    chunks = PostgresChunks(db)
    by_id = {a.inlabs_id: (aid, a) for aid, a in chunks.acts_to_chunk(limit=100)}
    for act, text, _ in acts_with_chunks:
        act_id, stored = by_id[act.inlabs_id]
        chunks.replace(act_id, stored.content_hash, [Chunk(0, text, "Portaria — Ministério X")])
    pending = dict(chunks.chunks_to_embed(MODEL, limit=100))
    vectors = {text: v for _, text, v in acts_with_chunks}
    chunks.set_embeddings(
        MODEL, [(cid, vectors[t.split("\n\n", 1)[1]]) for cid, t in pending.items()]
    )


def test_finds_acts_by_words_and_by_meaning(db):
    index(
        db,
        [
            (make_act("1"), "abertura de concurso público para auditor", [0.0, 0.0, 1.0]),
            (make_act("2"), "nomeação de servidores aprovados", [1.0, 0.0, 0.0]),
            (make_act("3"), "registro de preços de material de limpeza", [0.0, 1.0, 0.0]),
        ],
    )

    hits = PostgresSearch(db).hybrid("concurso", [1.0, 0.0, 0.0], MODEL, limit=2)

    assert {h.title for h in hits} == {"PORTARIA Nº 1", "PORTARIA Nº 2"}


def test_act_matching_words_and_meaning_ranks_first(db):
    index(
        db,
        [
            (make_act("1"), "concurso público", [0.0, 1.0, 0.0]),
            (make_act("2"), "concurso público para auditor", [1.0, 0.0, 0.0]),
            (make_act("3"), "edital de abertura", [0.9, 0.1, 0.0]),
        ],
    )

    hits = PostgresSearch(db).hybrid("concurso", [1.0, 0.0, 0.0], MODEL, limit=3)

    assert hits[0].title == "PORTARIA Nº 2"
    assert hits[0].excerpt == "concurso público para auditor"


def test_since_leaves_out_older_days(db):
    old = replace(make_act("1"), day=date(2026, 12, 1))
    index(
        db,
        [
            (old, "concurso público", [1.0, 0.0, 0.0]),
            (make_act("2"), "concurso público", [1.0, 0.0, 0.0]),
        ],
    )

    hits = PostgresSearch(db).hybrid(
        "concurso", [1.0, 0.0, 0.0], MODEL, limit=10, since=date(2026, 12, 11)
    )

    assert [h.title for h in hits] == ["PORTARIA Nº 2"]


def test_until_leaves_out_later_days(db):
    later = replace(make_act("2"), day=date(2026, 12, 12))
    index(
        db,
        [
            (make_act("1"), "concurso público", [1.0, 0.0, 0.0]),
            (later, "concurso público", [1.0, 0.0, 0.0]),
        ],
    )

    day = date(2026, 12, 11)
    hits = PostgresSearch(db).hybrid("concurso", [1.0, 0.0, 0.0], MODEL, 10, since=day, until=day)

    assert [h.title for h in hits] == ["PORTARIA Nº 1"]
