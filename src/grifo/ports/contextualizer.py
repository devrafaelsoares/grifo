from collections.abc import Sequence
from datetime import date
from typing import Protocol

from grifo.domain.act import Act


class Contextualizer(Protocol):
    """Contextual Retrieval: a short text that situates each chunk within its act."""

    model_name: str

    def contextualize(self, act: Act, chunks: Sequence[str]) -> list[str]:
        """One context per chunk, in the same order."""
        ...


class ContextRepository(Protocol):
    def acts_to_contextualize(
        self, day: date, limit: int
    ) -> list[tuple[int, Act, list[tuple[int, str]]]]:
        """Acts of the day with 2+ chunks and no LLM context yet: (act id, act, [(chunk id,
        chunk text)] in order)."""
        ...

    def set_contexts(self, contexts: Sequence[tuple[int, str]]) -> None:
        """Append each (chunk id, context) to the chunk's metadata header; the chunk's vectors
        are dropped so it is embedded again with the new context."""
        ...
