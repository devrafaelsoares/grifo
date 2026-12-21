import hashlib
from collections.abc import Sequence
from datetime import date

import psycopg
from psycopg import sql

from grifo.adapters.postgres.acts import COLUMNS
from grifo.domain.act import Act
from grifo.domain.chunking import Chunk

_act_cols = sql.SQL(", ").join(sql.Identifier("a", c) for c in COLUMNS)


class PostgresChunks:
    def __init__(self, conn: psycopg.Connection) -> None:
        self._conn = conn

    def acts_to_chunk(self, limit: int) -> list[tuple[int, Act]]:
        """Acts never chunked, or changed since; newest days first."""
        rows = self._conn.execute(
            sql.SQL(
                "SELECT a.id, {} FROM acts a WHERE NOT EXISTS"
                " (SELECT 1 FROM chunks c WHERE c.act_id = a.id AND c.act_hash = a.content_hash)"
                " ORDER BY a.day DESC, a.id LIMIT %s"
            ).format(_act_cols),
            (limit,),
        )
        return [(row[0], Act(*row[1:])) for row in rows]

    def replace(self, act_id: int, act_hash: str, chunks: Sequence[Chunk]) -> None:
        self.replace_many([(act_id, act_hash, chunks)])

    def replace_many(self, acts: Sequence[tuple[int, str, Sequence[Chunk]]]) -> None:
        """Swap the chunks of each (act id, act hash, chunks) in a single transaction: every
        commit costs a pg_search index segment, so one commit per act is slow."""
        with self._conn.transaction(), self._conn.cursor() as cur:
            cur.execute("DELETE FROM chunks WHERE act_id = ANY(%s)", ([a for a, _, _ in acts],))
            cur.executemany(
                "INSERT INTO chunks"
                " (act_id, act_hash, ordinal, text, context, day, section, root_organ, act_type)"
                " SELECT id, %s, %s, %s, %s, day, section, root_organ, act_type"
                " FROM acts WHERE id = %s",
                [
                    (act_hash, c.ordinal, c.text, c.context, act_id)
                    for act_id, act_hash, chunks in acts
                    for c in chunks
                ],
            )

    def acts_to_contextualize(
        self, day: date, limit: int
    ) -> list[tuple[int, Act, list[tuple[int, str]]]]:
        rows = self._conn.execute(
            sql.SQL(
                "SELECT a.id, {}, array_agg(c.id ORDER BY c.ordinal),"
                " array_agg(c.text ORDER BY c.ordinal)"
                " FROM acts a JOIN chunks c ON c.act_id = a.id"
                " WHERE a.day = %s AND c.day = %s"
                " GROUP BY a.id"
                " HAVING count(*) >= 2 AND bool_or(c.context_source = 'metadata')"
                " ORDER BY a.id LIMIT %s"
            ).format(_act_cols),
            (day, day, limit),
        )
        return [(row[0], Act(*row[1:-2]), list(zip(row[-2], row[-1], strict=True))) for row in rows]

    def set_contexts(self, contexts: Sequence[tuple[int, str]]) -> None:
        with self._conn.transaction(), self._conn.cursor() as cur:
            cur.executemany(
                "UPDATE chunks SET context = context || E'\\n' || %s, context_source = 'llm'"
                " WHERE id = %s AND context_source = 'metadata'",
                [(context, chunk_id) for chunk_id, context in contexts],
            )
            # The vectors embedded the old context: drop them so `grifo index` redoes them.
            cur.execute(
                "DELETE FROM chunk_embeddings WHERE chunk_id = ANY(%s)",
                ([chunk_id for chunk_id, _ in contexts],),
            )

    def chunks_to_embed(self, model: str, limit: int) -> list[tuple[int, str]]:
        """Chunks without a vector from this model, as the text to embed: context, blank line,
        chunk. Newest days first."""
        rows = self._conn.execute(
            "SELECT c.id, c.context || E'\\n\\n' || c.text FROM chunks c WHERE NOT EXISTS"
            " (SELECT 1 FROM chunk_embeddings e WHERE e.chunk_id = c.id AND e.model = %s)"
            " ORDER BY c.day DESC, c.id LIMIT %s",
            (model, limit),
        )
        return [(chunk_id, text) for chunk_id, text in rows]

    def set_embeddings(self, model: str, vectors: Sequence[tuple[int, Sequence[float]]]) -> None:
        with self._conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO chunk_embeddings (chunk_id, model, embedding)"
                " VALUES (%s, %s, %s::halfvec)"
                " ON CONFLICT (chunk_id, model) DO UPDATE SET embedding = EXCLUDED.embedding",
                [(chunk_id, model, str(list(v))) for chunk_id, v in vectors],
            )

    def ensure_vector_index(self, model: str, dimensions: int) -> None:
        """An HNSW index for this model's vectors. Queries must use the same expression,
        embedding::halfvec(N) with model = '...', for Postgres to pick it."""
        name = "chunk_embeddings_hnsw_" + hashlib.sha1(model.encode()).hexdigest()[:10]
        self._conn.execute(
            sql.SQL(
                "CREATE INDEX IF NOT EXISTS {} ON chunk_embeddings"
                " USING hnsw ((embedding::halfvec({})) halfvec_cosine_ops) WHERE model = {}"
            ).format(sql.Identifier(name), sql.Literal(dimensions), sql.Literal(model))
        )
