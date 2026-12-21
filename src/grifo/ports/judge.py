from dataclasses import dataclass
from typing import Protocol

from grifo.ports.search import Hit


@dataclass(frozen=True)
class Verdict:
    """Whether an act is what the person asked for, and what it means to them."""

    relevant: bool
    reason: str  # one sentence: why it is or is not relevant
    summary: str  # plain Portuguese, empty when not relevant


class Judge(Protocol):
    model_name: str

    def judge(self, interest: str, hit: Hit) -> Verdict: ...
