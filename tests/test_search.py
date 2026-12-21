from datetime import date

from grifo.ports.search import Hit
from grifo.use_cases.search import search

HIT = Hit(1, 0.03, date(2026, 12, 11), "DO1", "Portaria", "Ministério X", "PORTARIA Nº 1", "u", "t")


class FakeEmbedder:
    model_name = "m"

    def embed_query(self, text):
        return [len(text), 0.0]


class FakeIndex:
    def hybrid(self, query, vector, model, limit, since=None):
        self.call = (query, vector, model, limit, since)
        return [HIT]


def test_search_embeds_the_query_as_a_query_and_asks_the_index():
    index = FakeIndex()

    hits = search(index, FakeEmbedder(), "concurso", limit=5, since=date(2026, 12, 1))

    assert hits == [HIT]
    assert index.call == ("concurso", [8, 0.0], "m", 5, date(2026, 12, 1))
