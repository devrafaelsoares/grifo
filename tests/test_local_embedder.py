import math

import pytest

from radar.adapters.embeddings.local import LocalEmbedder

pytestmark = pytest.mark.model


@pytest.fixture(scope="module")
def embedder():
    return LocalEmbedder("intfloat/multilingual-e5-small", threads=4)


def cosine(a, b):
    return sum(x * y for x, y in zip(a, b, strict=True))


def test_vectors_are_normalized_with_the_model_dimensions(embedder):
    [vector] = embedder.embed(["Edital de concurso público para professor"])

    assert embedder.dimensions == len(vector) == 384
    assert math.isclose(math.sqrt(cosine(vector, vector)), 1.0, rel_tol=1e-3)


def test_query_lands_closer_to_the_related_passage(embedder):
    related, unrelated = embedder.embed(
        [
            "Abertura de inscrições para concurso público de analista de sistemas",
            "Autoriza o afastamento do país de servidor para missão oficial",
        ]
    )
    query = embedder.embed_query("vagas de concurso na área de TI")

    assert cosine(query, related) > cosine(query, unrelated)


def test_e5_models_get_their_query_and_passage_prefixes(embedder):
    assert (embedder.query_prefix, embedder.passage_prefix) == ("query: ", "passage: ")
