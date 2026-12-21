import json

import httpx
import pytest

from grifo.adapters.gemini.contextualizer import GeminiContextualizer
from grifo.adapters.gemini.judge import GeminiError
from tests.test_chunking import ACT
from tests.test_gemini_judge import FakeUsage


def reply(contexts, usage=None):
    body = {
        "candidates": [
            {
                "content": {"parts": [{"text": json.dumps({"contexts": contexts})}]},
                "finishReason": "STOP",
            }
        ]
    }
    if usage:
        body["usageMetadata"] = usage
    return httpx.Response(200, json=body)


def make(handler, **kwargs) -> GeminiContextualizer:
    http = httpx.Client(
        base_url=GeminiContextualizer.BASE_URL, transport=httpx.MockTransport(handler)
    )
    return GeminiContextualizer("key", "gemini-test", http=http, sleep=lambda _: None, **kwargs)


def test_one_call_per_act_with_every_chunk_numbered():
    prompts = []

    def handler(request):
        prompts.append(json.loads(request.content)["contents"][0]["parts"][0]["text"])
        return reply(["Trata da abertura.", "Trata das inscrições."])

    contexts = make(handler).contextualize(ACT, ["Art. 1º Abre.", "Art. 2º Inscrições."])

    assert contexts == ["Trata da abertura.", "Trata das inscrições."]
    assert len(prompts) == 1
    assert ACT.title in prompts[0]
    assert '<trecho n="1">\nArt. 1º Abre.\n</trecho>' in prompts[0]
    assert '<trecho n="2">\nArt. 2º Inscrições.\n</trecho>' in prompts[0]


def test_long_acts_go_in_windows_of_chunks():
    sizes = []

    def handler(request):
        prompt = json.loads(request.content)["contents"][0]["parts"][0]["text"]
        n = prompt.count("<trecho ")
        sizes.append(n)
        return reply([f"contexto {i}" for i in range(n)])

    contexts = make(handler, window=3).contextualize(ACT, [f"parte {i}" for i in range(7)])

    assert sizes == [3, 3, 1]
    assert len(contexts) == 7


def test_a_window_with_the_wrong_count_is_asked_again_in_halves():
    sizes = []

    def handler(request):
        n = json.loads(request.content)["contents"][0]["parts"][0]["text"].count("<trecho ")
        sizes.append(n)
        # Like the real model on long lists of near-identical items: it loses count above 2.
        return reply([f"c{i}" for i in range(n if n <= 2 else n - 1)])

    contexts = make(handler).contextualize(ACT, [f"parte {i}" for i in range(5)])

    assert sizes == [5, 2, 3, 1, 2]
    assert contexts == ["c0", "c1", "c0", "c0", "c1"]


def test_a_single_chunk_with_no_usable_context_is_an_error():
    with pytest.raises(GeminiError, match="1 chunks"):
        make(lambda r: reply([])).contextualize(ACT, ["a", "b"])


def test_usage_is_recorded_as_context_with_cached_tokens():
    usage = FakeUsage()
    meta = {"promptTokenCount": 800, "candidatesTokenCount": 30, "cachedContentTokenCount": 500}

    make(lambda r: reply(["x", "y"], meta), usage=usage).contextualize(ACT, ["a", "b"])

    assert usage.calls == [("gemini-test", "context", 800, 30, 500)]
