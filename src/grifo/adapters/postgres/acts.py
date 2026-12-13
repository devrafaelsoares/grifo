from collections.abc import Sequence
from dataclasses import astuple, fields

import psycopg
from psycopg import sql

from grifo.domain.act import Act
from grifo.ports.act_repository import SaveResult

COLUMNS = [f.name for f in fields(Act)]
_cols = sql.SQL(", ").join(map(sql.Identifier, COLUMNS))
_updates = sql.SQL(", ").join(
    sql.SQL("{0} = EXCLUDED.{0}").format(sql.Identifier(c)) for c in COLUMNS if c != "inlabs_id"
)


class PostgresActs:
    def __init__(self, conn: psycopg.Connection) -> None:
        self._conn = conn

    def save(self, acts: Sequence[Act]) -> SaveResult:
        # COPY into a staging table, then one upsert: fast for a whole day (~2k acts).
        with self._conn.transaction(), self._conn.cursor() as cur:
            cur.execute(
                sql.SQL(
                    "CREATE TEMP TABLE staging ON COMMIT DROP AS SELECT {} FROM acts WITH NO DATA"
                ).format(_cols)
            )
            with cur.copy(sql.SQL("COPY staging ({}) FROM STDIN").format(_cols)) as copy:
                for act in acts:
                    copy.write_row(astuple(act))
            cur.execute(
                sql.SQL(
                    # DISTINCT ON: the same act twice in one batch would make ON CONFLICT fail
                    "INSERT INTO acts ({cols}) SELECT DISTINCT ON (inlabs_id) {cols} FROM staging"
                    " ORDER BY inlabs_id"
                    " ON CONFLICT (inlabs_id) DO UPDATE SET {updates}, collected_at = now()"
                    " WHERE acts.content_hash <> EXCLUDED.content_hash"
                    " RETURNING (xmax = 0)"  # true when inserted, false when updated
                ).format(cols=_cols, updates=_updates)
            )
            inserted = [flag for (flag,) in cur.fetchall()]
        new = sum(inserted)
        return SaveResult(new, len(inserted) - new, len(acts) - len(inserted))
