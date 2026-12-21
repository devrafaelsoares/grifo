from collections.abc import Sequence
from datetime import date

import psycopg

from grifo.ports.interests import Interest, Match
from grifo.ports.judge import Verdict
from grifo.ports.search import Hit


class PostgresInterests:
    def __init__(self, conn: psycopg.Connection) -> None:
        self._conn = conn

    def add(self, description: str) -> int:
        row = self._conn.execute(
            "INSERT INTO interests (description) VALUES (%s) RETURNING id", (description.strip(),)
        ).fetchone()
        assert row is not None
        return int(row[0])

    def deactivate(self, interest_id: int) -> bool:
        cur = self._conn.execute(
            "UPDATE interests SET active = false WHERE id = %s AND active", (interest_id,)
        )
        return cur.rowcount == 1

    def active(self) -> list[Interest]:
        rows = self._conn.execute("SELECT id, description FROM interests WHERE active ORDER BY id")
        return [Interest(*row) for row in rows]

    def judged(self, interest_id: int, act_ids: Sequence[int]) -> set[int]:
        rows = self._conn.execute(
            "SELECT act_id FROM judgments WHERE interest_id = %s AND act_id = ANY(%s)",
            (interest_id, list(act_ids)),
        )
        return {act_id for (act_id,) in rows}

    def save_judgments(
        self, interest_id: int, model: str, judged: Sequence[tuple[Hit, int, Verdict]]
    ) -> None:
        with self._conn.transaction(), self._conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO judgments"
                " (interest_id, act_id, day, rank, score, relevant, reason, summary, model)"
                " SELECT %s, id, day, %s, %s, %s, %s, %s, %s FROM acts WHERE id = %s"
                " ON CONFLICT (interest_id, act_id) DO NOTHING",
                [
                    (
                        interest_id,
                        rank,
                        hit.score,
                        v.relevant,
                        v.reason,
                        v.summary,
                        model,
                        hit.act_id,
                    )
                    for hit, rank, v in judged
                ],
            )

    def matches(self, interest_id: int, day: date) -> list[Match]:
        rows = self._conn.execute(
            "SELECT a.id, a.day, a.section, a.act_type, a.organ, a.title, a.url, j.summary"
            " FROM judgments j JOIN acts a ON a.id = j.act_id"
            " WHERE j.interest_id = %s AND j.day = %s AND j.relevant ORDER BY j.rank",
            (interest_id, day),
        )
        return [Match(*row) for row in rows]
