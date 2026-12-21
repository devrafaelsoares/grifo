from dataclasses import replace
from datetime import date

from grifo.ports.judge import Verdict
from grifo.ports.search import Hit
from grifo.use_cases.search import search, search_and_judge

HIT = Hit(
    1, 0.03, date(2026, 12, 11), "DO1", "Portaria", "Ministério X", "PORTARIA Nº 1", "u", "t", "b"
)


class FakeEmbedder:
    model_name = "m"

    def embed_query(self, text):
        return [len(text), 0.0]


class FakeIndex:
    def hybrid(self, query, vector, model, limit, since=None, until=None):
        self.call = (query, vector, model, limit, since, until)
        return [HIT]


def test_search_embeds_the_query_as_a_query_and_asks_the_index():
    index = FakeIndex()

    hits = search(index, FakeEmbedder(), "concurso", limit=5, since=date(2026, 12, 1))

    assert hits == [HIT]
    assert index.call == ("concurso", [8, 0.0], "m", 5, date(2026, 12, 1), None)


class FakeJudge:
    def judge(self, interest, hit):
        return Verdict(hit.title.endswith("1"), "porque sim", f"resumo de {hit.title}")


def test_search_and_judge_keeps_relevant_acts_in_search_order():
    hits = [replace(HIT, act_id=i, title=f"PORTARIA Nº {i}") for i in (11, 2, 1)]
    index = FakeIndex()
    index.hybrid = lambda *a, **k: hits

    judged = search_and_judge(index, FakeEmbedder(), FakeJudge(), "concurso", limit=3)

    assert [(h.title, v.summary) for h, v in judged] == [
        ("PORTARIA Nº 11", "resumo de PORTARIA Nº 11"),
        ("PORTARIA Nº 1", "resumo de PORTARIA Nº 1"),
    ]
