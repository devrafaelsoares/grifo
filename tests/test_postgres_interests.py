from dataclasses import replace
from datetime import date

import psycopg
import pytest

from grifo.adapters.postgres.acts import PostgresActs
from grifo.adapters.postgres.interests import PostgresInterests
from grifo.ports.judge import Verdict
from grifo.ports.search import Hit
from tests.test_postgres_acts import make_act

DAY = date(2026, 12, 11)


def stored_hits(db, *acts) -> list[Hit]:
    """Hits for acts saved in the database, so judgments can reference them."""
    acts = [make_act(a) if isinstance(a, str) else a for a in acts]
    PostgresActs(db).save(acts)
    ids = dict(db.execute("SELECT inlabs_id, id FROM acts").fetchall())
    return [
        Hit(ids[a.inlabs_id], 0.03, a.day, a.section, a.act_type, a.organ, a.title, a.url, "t", "b")
        for a in acts
    ]


def test_interests_can_be_added_listed_and_deactivated(db):
    interests = PostgresInterests(db)
    first = interests.add("concursos para professor")
    second = interests.add("licitações de TI")

    assert interests.deactivate(first) is True
    assert interests.deactivate(999) is False
    assert [(i.id, i.description) for i in interests.active()] == [(second, "licitações de TI")]


def test_empty_interest_is_refused(db):
    with pytest.raises(psycopg.errors.CheckViolation):
        PostgresInterests(db).add("  ")


def test_judged_acts_are_remembered_per_interest(db):
    interests = PostgresInterests(db)
    mine, other = interests.add("a"), interests.add("b")
    hit1, hit2 = stored_hits(db, "1", "2")

    interests.save_judgments(mine, "gemini-x", [(hit1, 1, Verdict(False, "não trata disso", ""))])

    assert interests.judged(mine, [hit1.act_id, hit2.act_id]) == {hit1.act_id}
    assert interests.judged(other, [hit1.act_id, hit2.act_id]) == set()


def test_matches_are_the_relevant_judgments_of_the_day(db):
    interests = PostgresInterests(db)
    mine = interests.add("concursos")
    hit1, hit2, older = stored_hits(db, "1", "2", replace(make_act("3"), day=date(2026, 12, 10)))

    interests.save_judgments(
        mine,
        "gemini-x",
        [
            (hit1, 2, Verdict(True, "é concurso", "Abriu concurso.")),
            (hit2, 1, Verdict(False, "não é", "")),
            (older, 3, Verdict(True, "é concurso", "Outro dia.")),
        ],
    )

    matches = interests.matches(mine, DAY)
    assert [(m.title, m.summary) for m in matches] == [("PORTARIA Nº 1", "Abriu concurso.")]
