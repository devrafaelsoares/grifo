from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Protocol

from grifo.ports.judge import Verdict
from grifo.ports.search import Hit


@dataclass(frozen=True)
class Interest:
    id: int
    description: str


@dataclass(frozen=True)
class Match:
    """An act the judge found relevant to an interest."""

    act_id: int
    day: date
    section: str
    act_type: str
    organ: str
    title: str
    url: str
    summary: str


class InterestRepository(Protocol):
    def add(self, description: str) -> int: ...
    def deactivate(self, interest_id: int) -> bool: ...
    def active(self) -> list[Interest]: ...
    def judged(self, interest_id: int, act_ids: Sequence[int]) -> set[int]:
        """The given acts that already have a verdict for this interest."""
        ...

    def save_judgments(
        self, interest_id: int, model: str, judged: Sequence[tuple[Hit, int, Verdict]]
    ) -> None:
        """Store (hit, rank in the search, verdict) for each judged act."""
        ...

    def matches(self, interest_id: int, day: date) -> list[Match]:
        """Acts of that DOU day judged relevant, best search rank first."""
        ...
