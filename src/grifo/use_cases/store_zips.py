from collections.abc import Callable, Iterable, Sequence
from pathlib import Path

from grifo.domain.act import Act
from grifo.ports.act_repository import ActRepository, SaveResult


def store_zips(
    zips: Iterable[Path], parse: Callable[[bytes], Sequence[Act]], repository: ActRepository
) -> SaveResult:
    """Parse each ZIP and save its acts, one ZIP per batch. Safe to rerun."""
    total = SaveResult()
    for path in zips:
        total += repository.save(parse(path.read_bytes()))
    return total
