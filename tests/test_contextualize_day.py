from dataclasses import replace
from datetime import date

from grifo.use_cases.contextualize_day import contextualize_day
from tests.test_chunking import ACT

DAY = date(2026, 12, 11)


class FakeChunks:
    def __init__(self, acts):
        self.pending = acts  # [(act_id, act, [(chunk_id, text)])]
        self.contexts: dict[int, str] = {}

    def acts_to_contextualize(self, day, limit):
        assert day == DAY
        todo = [a for a in self.pending if a[2][0][0] not in self.contexts]
        return todo[:limit]

    def set_contexts(self, contexts):
        self.contexts.update(contexts)


class FakeContextualizer:
    model_name = "gemini-x"

    def contextualize(self, act, chunks):
        return [f"{act.inlabs_id}: {text}" for text in chunks]


def test_every_pending_act_of_the_day_gets_a_context_per_chunk():
    acts = [
        (1, replace(ACT, inlabs_id="1"), [(10, "a"), (11, "b")]),
        (2, replace(ACT, inlabs_id="2"), [(20, "c"), (21, "d"), (22, "e")]),
    ]
    repo = FakeChunks(acts)

    done = contextualize_day(repo, FakeContextualizer(), DAY, batch=1)

    assert done == (2, 5)
    assert repo.contexts == {10: "1: a", 11: "1: b", 20: "2: c", 21: "2: d", 22: "2: e"}


def test_max_acts_stops_early():
    acts = [
        (i, replace(ACT, inlabs_id=str(i)), [(i * 10, "x"), (i * 10 + 1, "y")]) for i in (1, 2, 3)
    ]
    repo = FakeChunks(acts)

    done = contextualize_day(repo, FakeContextualizer(), DAY, max_acts=2, batch=1)

    assert done == (2, 4)
