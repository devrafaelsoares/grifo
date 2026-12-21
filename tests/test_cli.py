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


def test_interests_are_added_listed_and_removed(db, monkeypatch, tmp_path):
    from tests.conftest import TEST_DATABASE_URL

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DATABASE_URL", TEST_DATABASE_URL)
    runner = CliRunner()

    added = runner.invoke(app, ["interest", "add", "concursos para professor"])
    runner.invoke(app, ["interest", "add", "licitações de TI"])
    removed = runner.invoke(app, ["interest", "remove", "1"])
    missing = runner.invoke(app, ["interest", "remove", "99"])
    listed = runner.invoke(app, ["interest", "list"])

    assert added.exit_code == 0, added.output
    assert "1" in added.output
    assert removed.exit_code == 0
    assert missing.exit_code == 1
    assert "licitações de TI" in listed.output
    assert "concursos para professor" not in listed.output


def test_match_without_gemini_key_explains_what_is_missing(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    result = CliRunner().invoke(app, ["match", "--day", "2026-12-11"])

    assert result.exit_code == 2
    assert "GEMINI_API_KEY" in result.output


def test_usage_reports_tokens_per_day(db, monkeypatch, tmp_path):
    from grifo.adapters.postgres.llm_usage import PostgresLlmUsage
    from tests.conftest import TEST_DATABASE_URL

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DATABASE_URL", TEST_DATABASE_URL)
    monkeypatch.setenv("LLM_DAILY_TOKEN_LIMIT", "5000")
    PostgresLlmUsage(db).record("gemini-x", "judge", 900, 40)

    result = CliRunner().invoke(app, ["usage"])

    assert result.exit_code == 0, result.output
    assert "daily budget: 5,000 tokens" in result.output
    assert "gemini-x  1 calls  900 in + 40 out = 940" in result.output
