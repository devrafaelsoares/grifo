import json
from datetime import date

import httpx
import pytest

from grifo.adapters.gemini.judge import GeminiError, GeminiJudge
from grifo.ports.judge import Verdict
from grifo.ports.search import Hit

HIT = Hit(
    act_id=1,
    score=0.03,
    day=date(2026, 12, 1),
    section="DO3",
    act_type="Edital de Concurso Público",
    organ="Ministério da Educação/Universidade Federal do Oeste do Pará",
    title="EDITAL Nº 1 - CESCON/UFOPA",
    url="http://example/1",
    excerpt="CONCURSO PÚBLICO PARA PROFESSOR",
    body="CONCURSO PÚBLICO PARA PROFESSOR DA CARREIRA DO MAGISTÉRIO SUPERIOR. Inscrições: 10/01.",
)


def gemini_reply(payload: dict | str, finish: str = "STOP") -> httpx.Response:
    text = payload if isinstance(payload, str) else json.dumps(payload)
    return httpx.Response(
        200,
        json={
            "candidates": [{"content": {"parts": [{"text": text}]}, "finishReason": finish}],
        },
    )


def make_judge(handler, **kwargs) -> GeminiJudge:
    http = httpx.Client(base_url=GeminiJudge.BASE_URL, transport=httpx.MockTransport(handler))
    return GeminiJudge("key", "gemini-test", http=http, sleep=lambda _: None, **kwargs)


def test_judge_sends_interest_and_act_and_reads_the_verdict():
    seen = {}

    def handler(request):
        seen["path"] = request.url.path
        seen["key"] = request.headers["x-goog-api-key"]
        seen["body"] = json.loads(request.content)
        return gemini_reply(
            {"relevant": True, "reason": "É um concurso para professor.", "summary": "Abriu."}
        )

    verdict = make_judge(handler).judge("concursos para professor", HIT)

    assert verdict == Verdict(True, "É um concurso para professor.", "Abriu.")
    assert seen["path"] == "/v1beta/models/gemini-test:generateContent"
    assert seen["key"] == "key"
    prompt = seen["body"]["contents"][0]["parts"][0]["text"]
    assert "concursos para professor" in prompt
    assert "Inscrições: 10/01." in prompt
    assert seen["body"]["generationConfig"]["responseMimeType"] == "application/json"


def test_act_text_is_cut_to_the_limit():
    seen = {}

    def handler(request):
        seen["prompt"] = json.loads(request.content)["contents"][0]["parts"][0]["text"]
        return gemini_reply({"relevant": False, "reason": "não", "summary": ""})

    make_judge(handler, max_act_chars=20).judge("x", HIT)

    assert "CONCURSO PÚBLICO PAR" in seen["prompt"]
    assert "MAGISTÉRIO" not in seen["prompt"]


def test_judge_retries_when_rate_limited():
    replies = iter(
        [
            httpx.Response(429),
            httpx.Response(503),
            gemini_reply({"relevant": False, "reason": "não", "summary": ""}),
        ]
    )

    verdict = make_judge(lambda r: next(replies)).judge("x", HIT)

    assert verdict.relevant is False


def test_judge_gives_up_after_the_last_attempt():
    judge = make_judge(lambda r: httpx.Response(503), attempts=2)

    with pytest.raises(GeminiError, match="503"):
        judge.judge("x", HIT)


@pytest.mark.parametrize(
    "reply",
    [
        gemini_reply("not json"),
        gemini_reply({"relevant": "yes"}),
        gemini_reply({"relevant": True, "reason": "r", "summary": "s"}, finish="SAFETY"),
        httpx.Response(200, json={"promptFeedback": {"blockReason": "SAFETY"}}),
        httpx.Response(400, json={"error": {"message": "API key not valid"}}),
    ],
)
def test_judge_rejects_unusable_replies(reply):
    with pytest.raises(GeminiError):
        make_judge(lambda r: reply).judge("x", HIT)


class FakeUsage:
    def __init__(self, spent=0):
        self.spent, self.calls = spent, []

    def spent_today(self):
        return self.spent

    def record(self, model, purpose, input_tokens, output_tokens, cached_tokens=0):
        self.calls.append((model, purpose, input_tokens, output_tokens, cached_tokens))


def test_judge_records_the_tokens_gemini_reports():
    reply = gemini_reply({"relevant": False, "reason": "não", "summary": ""})
    body = reply.json() | {"usageMetadata": {"promptTokenCount": 900, "candidatesTokenCount": 40}}
    usage = FakeUsage()

    make_judge(
        lambda r: httpx.Response(200, json=body), usage=usage, daily_token_limit=10_000
    ).judge("x", HIT)

    assert usage.calls == [("gemini-test", "judge", 900, 40, 0)]


def test_judge_stops_before_calling_gemini_once_the_daily_budget_is_spent():
    calls = []

    def handler(request):
        calls.append(request)
        return gemini_reply({"relevant": False, "reason": "não", "summary": ""})

    judge = make_judge(handler, usage=FakeUsage(spent=10_000), daily_token_limit=10_000)

    with pytest.raises(GeminiError, match="budget"):
        judge.judge("x", HIT)
    assert calls == []
