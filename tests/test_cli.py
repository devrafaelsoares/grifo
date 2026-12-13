from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
import typer
from typer.testing import CliRunner

from grifo.cli import app, parse_day


def test_parse_day_uses_brasilia_time():
    # 01:00 UTC on Dec 12 is still Dec 11 in Brasília (UTC-3)
    now = datetime(2026, 12, 12, 1, 0, tzinfo=ZoneInfo("UTC"))

    assert parse_day("today", now) == date(2026, 12, 11)
    assert parse_day("yesterday", now) == date(2026, 12, 10)
    assert parse_day("2026-11-30", now) == date(2026, 11, 30)


def test_parse_day_rejects_garbage():
    with pytest.raises(typer.BadParameter):
        parse_day("someday")


def test_collect_without_credentials_explains_what_is_missing(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)  # no .env here
    monkeypatch.delenv("INLABS_EMAIL", raising=False)
    monkeypatch.delenv("INLABS_PASSWORD", raising=False)

    result = CliRunner().invoke(app, ["collect", "--day", "2026-12-11"])

    assert result.exit_code == 2
    assert "INLABS_EMAIL" in result.output


def test_load_stores_the_acts_of_zips_on_disk(db, monkeypatch, tmp_path):
    import zipfile

    from tests.conftest import TEST_DATABASE_URL

    fixtures = Path(__file__).parent / "fixtures" / "inlabs"
    folder = tmp_path / "zips" / "2026-12-11"
    folder.mkdir(parents=True)
    with zipfile.ZipFile(folder / "2026-12-11-DO1.zip", "w") as zf:
        for xml in fixtures.glob("*.xml"):
            zf.write(xml, xml.name)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("DATABASE_URL", TEST_DATABASE_URL)

    result = CliRunner().invoke(app, ["load"])

    assert result.exit_code == 0, result.output
    assert "3 new" in result.output
    assert db.execute("SELECT count(*) FROM acts").fetchone() == (3,)


@pytest.mark.model
def test_index_chunks_and_embeds_stored_acts(db, monkeypatch, tmp_path):
    test_load_stores_the_acts_of_zips_on_disk(db, monkeypatch, tmp_path)
    monkeypatch.setenv("EMBEDDING_MODEL", "intfloat/multilingual-e5-small")
    monkeypatch.setenv("EMBEDDING_THREADS", "4")

    result = CliRunner().invoke(app, ["index"])

    assert result.exit_code == 0, result.output
    chunks = db.execute("SELECT count(*) FROM chunks").fetchone()[0]
    vectors = db.execute(
        "SELECT count(*), min(vector_dims(embedding)) FROM chunk_embeddings"
        " WHERE model = 'intfloat/multilingual-e5-small'"
    ).fetchone()
    assert chunks >= 3
    assert vectors == (chunks, 384)
