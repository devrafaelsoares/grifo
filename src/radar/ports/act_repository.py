from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from radar.domain.act import Act


@dataclass(frozen=True)
class SaveResult:
    new: int = 0
    updated: int = 0
    unchanged: int = 0

    def __add__(self, other: "SaveResult") -> "SaveResult":
        return SaveResult(
            self.new + other.new, self.updated + other.updated, self.unchanged + other.unchanged
        )


class ActRepository(Protocol):
    def save(self, acts: Sequence[Act]) -> SaveResult:
        """Insert new acts, update the ones whose content changed, skip the rest."""
        ...
