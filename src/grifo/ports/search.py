from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Protocol


@dataclass(frozen=True)
class Hit:
    """One act found by a search, with the chunk that matched best."""

    act_id: int
    score: float
    day: date
    section: str
    act_type: str
    organ: str
    title: str
    url: str
    excerpt: str  # the chunk that matched best
    body: str  # the whole act, as plain text


class ActSearch(Protocol):
    def hybrid(
        self,
        query: str,
        vector: Sequence[float],
        model: str,
        limit: int,
        since: date | None = None,
        until: date | None = None,
    ) -> list[Hit]: ...
