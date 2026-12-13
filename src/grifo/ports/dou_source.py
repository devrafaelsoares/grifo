from datetime import date
from typing import Protocol

from grifo.domain.section import Section


class DouSource(Protocol):
    def download(self, day: date, section: Section) -> bytes | None:
        """The section's ZIP for the day, or None when that section was not published."""
        ...
