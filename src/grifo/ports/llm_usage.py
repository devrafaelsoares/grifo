from typing import Protocol


class LlmUsage(Protocol):
    """Token accounting for LLM calls, so a daily budget can stop runaway spending."""

    def spent_today(self) -> int:
        """Input plus output tokens of today's calls, today counted in Brasília time."""
        ...

    def record(
        self,
        model: str,
        purpose: str,
        input_tokens: int,
        output_tokens: int,
        cached_tokens: int = 0,
    ) -> None:
        """cached_tokens: the part of input_tokens served from the provider's cache."""
        ...
