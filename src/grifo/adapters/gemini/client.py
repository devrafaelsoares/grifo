"""What every Gemini call shares: REST with retries, the daily token budget and usage records."""

import json
import time
from collections.abc import Callable
from types import TracebackType
from typing import Any, Self

import httpx

from grifo.ports.llm_usage import LlmUsage


class GeminiError(Exception):
    pass


class GeminiModel:
    BASE_URL = "https://generativelanguage.googleapis.com"

    def __init__(
        self,
        api_key: str,
        model: str,
        *,
        http: httpx.Client | None = None,
        attempts: int = 4,
        sleep: Callable[[float], None] = time.sleep,
        usage: LlmUsage | None = None,
        daily_token_limit: int = 0,  # 0: no limit
    ) -> None:
        self.model_name = model
        self._http = http or httpx.Client(base_url=self.BASE_URL, timeout=120)
        self._http.headers["x-goog-api-key"] = api_key
        self._attempts = attempts
        self._sleep = sleep
        self._usage = usage
        self._daily_token_limit = daily_token_limit

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self, exc: type[BaseException] | None, value: BaseException | None, tb: TracebackType | None
    ) -> None:
        self._http.close()

    def _generate_json(self, body: dict[str, Any], purpose: str) -> Any:
        """The reply's JSON text, parsed. Refusals and early stops raise GeminiError."""
        reply = self._generate(body, purpose)
        try:
            candidate = reply["candidates"][0]
            if candidate.get("finishReason") != "STOP":
                raise GeminiError(f"Gemini stopped early: {candidate.get('finishReason')}")
            return json.loads(candidate["content"]["parts"][0]["text"])
        except (KeyError, IndexError, ValueError) as exc:
            raise GeminiError(f"unusable Gemini reply: {json.dumps(reply)[:300]}") from exc

    def _generate(self, body: dict[str, Any], purpose: str) -> dict[str, Any]:
        # Checked per call: with concurrent calls it can overshoot by the calls in flight.
        if self._usage and self._daily_token_limit:
            spent = self._usage.spent_today()
            if spent >= self._daily_token_limit:
                raise GeminiError(
                    f"daily LLM token budget reached ({spent} of {self._daily_token_limit} tokens);"
                    " raise LLM_DAILY_TOKEN_LIMIT or wait for tomorrow"
                )
        reply = self._post(body)
        if self._usage:
            meta = reply.get("usageMetadata", {})
            self._usage.record(
                self.model_name,
                purpose,
                int(meta.get("promptTokenCount", 0)),
                # thinking tokens are billed as output
                int(meta.get("candidatesTokenCount", 0)) + int(meta.get("thoughtsTokenCount", 0)),
                int(meta.get("cachedContentTokenCount", 0)),
            )
        return reply

    def _post(self, body: dict[str, Any]) -> dict[str, Any]:
        url = f"/v1beta/models/{self.model_name}:generateContent"
        for attempt in range(self._attempts):
            try:
                response = self._http.post(url, json=body)
                # 429: over the rate limit; 5xx: Gemini overloaded. Both pass with time.
                if response.status_code != 429 and response.status_code < 500:
                    if response.is_error:
                        raise GeminiError(f"HTTP {response.status_code}: {response.text[:300]}")
                    return response.json()  # type: ignore[no-any-return]
                error = f"HTTP {response.status_code}"
            except httpx.TransportError as exc:
                error = repr(exc)
            if attempt < self._attempts - 1:
                self._sleep(2**attempt)
        raise GeminiError(f"Gemini failed after {self._attempts} attempts: {error}")
