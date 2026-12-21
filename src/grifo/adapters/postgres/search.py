from collections.abc import Sequence
from datetime import date

import psycopg
from psycopg import sql

from grifo.ports.search import Hit

# Reciprocal rank fusion: each list adds 1 / (RRF_K + rank). 60 is the usual constant.
RRF_K = 60

_QUERY = """
WITH lexical AS (
  SELECT id, row_number() OVER () AS rank FROM (
    SELECT id FROM chunks
    WHERE (text ||| %(q)s OR context ||| %(q)s)
      AND (%(since)s::date IS NULL OR day >= %(since)s)
      AND (%(until)s::date IS NULL OR day <= %(until)s)
    ORDER BY pdb.score(id) DESC LIMIT %(k)s) t
), semantic AS (
  SELECT id, row_number() OVER () AS rank FROM (
    SELECT e.chunk_id AS id FROM chunk_embeddings e JOIN chunks c ON c.id = e.chunk_id
    WHERE e.model = %(model)s
      AND (%(since)s::date IS NULL OR c.day >= %(since)s)
      AND (%(until)s::date IS NULL OR c.day <= %(until)s)
    ORDER BY e.embedding::halfvec({dims}) <=> %(v)s::halfvec({dims}) LIMIT %(k)s) t
), fused AS (
  SELECT id, sum(1.0 / ({rrf_k} + rank)) AS score
  FROM (SELECT * FROM lexical UNION ALL SELECT * FROM semantic) r GROUP BY id
), best AS (
  SELECT DISTINCT ON (c.act_id) c.act_id, f.score, c.text
  FROM fused f JOIN chunks c ON c.id = f.id ORDER BY c.act_id, f.score DESC
)
SELECT b.act_id, b.score, a.day, a.section, a.act_type, a.organ, a.title, a.url, b.text, a.body
FROM best b JOIN acts a ON a.id = b.act_id ORDER BY b.score DESC, a.day DESC LIMIT %(limit)s
"""


class PostgresSearch:
    def __init__(self, conn: psycopg.Connection) -> None:
        self._conn = conn
        # Lets the HNSW scan keep going when filters (day) drop the nearest rows.
        conn.execute("SET hnsw.iterative_scan = relaxed_order")

    def hybrid(
        self,
        query: str,
        vector: Sequence[float],
        model: str,
        limit: int,
        since: date | None = None,
        until: date | None = None,
    ) -> list[Hit]:
        """Acts matching the query by words (BM25) or by meaning (vectors), fused by rank."""
        # The vector cast must match the per-model HNSW index expression, embedding::halfvec(N).
        statement = sql.SQL(_QUERY).format(dims=sql.Literal(len(vector)), rrf_k=sql.Literal(RRF_K))
        rows = self._conn.execute(
            statement,
            {
                "q": query,
                "v": str(list(vector)),
                "model": model,
                "since": since,
                "until": until,
                "k": max(50, limit * 5),
                "limit": limit,
            },
        )
        return [Hit(row[0], float(row[1]), *row[2:]) for row in rows]
