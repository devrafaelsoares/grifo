from dataclasses import replace
from datetime import date

from grifo.ports.interests import Interest, Match
from grifo.ports.judge import Verdict
from grifo.ports.search import Hit
from grifo.use_cases.match_day import match_day

DAY = date(2026, 12, 11)
HIT = Hit(0, 0.03, DAY, "DO3", "Edital", "UFPA", "EDITAL", "u", "trecho", "corpo")


class FakeEmbedder:
    model_name = "e5"

    def embed_query(self, text):
        return [1.0]


class FakeIndex:
    def __init__(self, hits):
        self.hits, self.calls = hits, []

    def hybrid(self, query, vector, model, limit, since=None, until=None):
        self.calls.append((query, limit, since, until))
        return self.hits


class FakeJudge:
    model_name = "gemini-x"

    def __init__(self):
        self.judged = []

    def judge(self, interest, hit):
        self.judged.append((interest, hit.act_id))
        return Verdict(hit.act_id % 2 == 1, "motivo", f"resumo {hit.act_id}")


class FakeInterests:
    def __init__(self, *descriptions):
        self.interests = [Interest(i, d) for i, d in enumerate(descriptions, 1)]
        self.saved: dict[int, list] = {}

    def active(self):
        return self.interests

    def judged(self, interest_id, act_ids):
        return {h.act_id for h, _, _ in self.saved.get(interest_id, [])} & set(act_ids)

    def save_judgments(self, interest_id, model, judged):
        assert model == "gemini-x"
        self.saved.setdefault(interest_id, []).extend(judged)

    def matches(self, interest_id, day):
        return [
            Match(h.act_id, h.day, h.section, h.act_type, h.organ, h.title, h.url, v.summary)
            for h, _, v in self.saved.get(interest_id, [])
            if v.relevant and h.day == day
        ]


def hits(*act_ids):
    return [replace(HIT, act_id=i) for i in act_ids]


def test_each_interest_is_searched_on_that_day_and_judged():
    index, judge = FakeIndex(hits(1, 2, 3)), FakeJudge()
    interests = FakeInterests("concursos", "licitações")

    results = match_day(interests, index, FakeEmbedder(), judge, DAY, limit=3)

    assert index.calls == [("concursos", 3, DAY, DAY), ("licitações", 3, DAY, DAY)]
    assert [(r.interest.description, r.judged_now) for r in results] == [
        ("concursos", 3),
        ("licitações", 3),
    ]
    assert [m.summary for m in results[0].matches] == ["resumo 1", "resumo 3"]
    assert [(h.act_id, rank) for h, rank, _ in interests.saved[1]] == [(1, 1), (2, 2), (3, 3)]


def test_acts_already_judged_are_not_sent_to_the_judge_again():
    interests = FakeInterests("concursos")
    match_day(interests, FakeIndex(hits(1, 2)), FakeEmbedder(), FakeJudge(), DAY)
    judge = FakeJudge()

    results = match_day(interests, FakeIndex(hits(1, 2, 3)), FakeEmbedder(), judge, DAY)

    assert judge.judged == [("concursos", 3)]
    assert results[0].judged_now == 1
    assert [m.act_id for m in results[0].matches] == [1, 3]
