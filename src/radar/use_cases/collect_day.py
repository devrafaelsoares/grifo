from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Literal

from radar.domain.section import Section
from radar.ports.dou_source import DouSource

Status = Literal["downloaded", "updated", "unchanged", "missing", "failed"]


@dataclass(frozen=True)
class CollectResult:
    section: Section
    status: Status
    size: int = 0
    error: str = ""


def collect_day(
    source: DouSource, day: date, sections: Iterable[Section], data_dir: Path
) -> list[CollectResult]:
    """Download the day's ZIPs into data_dir/zips/<day>/. Safe to rerun: extra editions grow
    during the day, so every run downloads again and only rewrites what changed."""
    folder = data_dir / "zips" / day.isoformat()
    results = []
    for section in sections:
        try:
            content = source.download(day, section)
        except Exception as exc:  # one bad section must not cost the others
            results.append(CollectResult(section, "failed", error=str(exc)))
            continue
        if content is None:
            results.append(CollectResult(section, "missing"))
            continue
        path = folder / f"{day.isoformat()}-{section}.zip"
        status: Status = "downloaded"
        if path.exists():
            status = "unchanged" if path.read_bytes() == content else "updated"
        if status != "unchanged":
            folder.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".part")
            tmp.write_bytes(content)
            tmp.replace(path)  # atomic: a crash never leaves a half-written ZIP
        results.append(CollectResult(section, status, len(content)))
    return results
