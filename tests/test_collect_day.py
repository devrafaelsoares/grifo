from datetime import date

from radar.domain.section import Section
from radar.use_cases.collect_day import collect_day

DAY = date(2026, 12, 11)


class FakeSource:
    def __init__(self, files: dict[Section, bytes | Exception]):
        self.files = files

    def download(self, day: date, section: Section) -> bytes | None:
        content = self.files.get(section)
        if isinstance(content, Exception):
            raise content
        return content


def test_saves_each_published_section_under_its_day(tmp_path):
    source = FakeSource({Section.DO1: b"PK one", Section.DO2: b"PK two"})

    results = collect_day(source, DAY, [Section.DO1, Section.DO2], tmp_path)

    assert (tmp_path / "zips/2026-12-11/2026-12-11-DO1.zip").read_bytes() == b"PK one"
    assert (tmp_path / "zips/2026-12-11/2026-12-11-DO2.zip").read_bytes() == b"PK two"
    assert [(r.section, r.status) for r in results] == [
        (Section.DO1, "downloaded"),
        (Section.DO2, "downloaded"),
    ]


def test_reports_sections_not_published(tmp_path):
    results = collect_day(FakeSource({}), DAY, [Section.DO1E], tmp_path)

    assert results[0].status == "missing"
    assert not (tmp_path / "zips/2026-12-11/2026-12-11-DO1E.zip").exists()


def test_running_twice_reports_unchanged_and_picks_up_new_content(tmp_path):
    source = FakeSource({Section.DO1E: b"PK first extra"})
    collect_day(source, DAY, [Section.DO1E], tmp_path)

    again = collect_day(source, DAY, [Section.DO1E], tmp_path)
    source.files[Section.DO1E] = b"PK first and second extra"
    updated = collect_day(source, DAY, [Section.DO1E], tmp_path)

    assert again[0].status == "unchanged"
    assert updated[0].status == "updated"
    path = tmp_path / "zips/2026-12-11/2026-12-11-DO1E.zip"
    assert path.read_bytes() == b"PK first and second extra"


def test_a_failing_section_does_not_stop_the_others(tmp_path):
    source = FakeSource({Section.DO3E: RuntimeError("Request Rejected"), Section.DO1: b"PK one"})

    results = collect_day(source, DAY, [Section.DO3E, Section.DO1], tmp_path)

    assert [(r.section, r.status) for r in results] == [
        (Section.DO3E, "failed"),
        (Section.DO1, "downloaded"),
    ]
    assert "Request Rejected" in results[0].error
