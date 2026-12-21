from datetime import date

import psycopg

# The DOU day: budgets reset at midnight in Brasília, not on the server's clock.
_TODAY = "(now() AT TIME ZONE 'America/Sao_Paulo')::date"


class PostgresLlmUsage:
    def __init__(self, conn: psycopg.Connection) -> None:
        self._conn = conn

    def spent_today(self) -> int:
        row = self._conn.execute(
            "SELECT coalesce(sum(input_tokens + output_tokens), 0) FROM llm_calls"
            f" WHERE (at AT TIME ZONE 'America/Sao_Paulo')::date = {_TODAY}"
        ).fetchone()
        assert row is not None
        return int(row[0])

    def record(
        self,
        model: str,
        purpose: str,
        input_tokens: int,
        output_tokens: int,
        cached_tokens: int = 0,
    ) -> None:
        self._conn.execute(
            "INSERT INTO llm_calls (model, purpose, input_tokens, output_tokens, cached_tokens)"
            " VALUES (%s, %s, %s, %s, %s)",
            (model, purpose, input_tokens, output_tokens, cached_tokens),
        )

    def by_day(self, days: int) -> list[tuple[date, str, int, int, int, int]]:
        """(day, model, calls, input, output and cached tokens) per day, newest first."""
        rows = self._conn.execute(
            "SELECT (at AT TIME ZONE 'America/Sao_Paulo')::date AS day, model, count(*),"
            " sum(input_tokens), sum(output_tokens), sum(cached_tokens) FROM llm_calls"
            f" WHERE (at AT TIME ZONE 'America/Sao_Paulo')::date > {_TODAY} - %s"
            " GROUP BY 1, 2 ORDER BY 1 DESC, 2",
            (days,),
        )
        return [(d, m, int(c), int(i), int(o), int(k)) for d, m, c, i, o, k in rows]
