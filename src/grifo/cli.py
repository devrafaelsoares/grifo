import time
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Annotated
from zoneinfo import ZoneInfo

import typer

from grifo.adapters.gemini.judge import GeminiError, GeminiJudge
from grifo.adapters.inlabs.client import InlabsClient, InlabsError
from grifo.adapters.inlabs.parser import parse_zip
from grifo.adapters.postgres.acts import PostgresActs
from grifo.adapters.postgres.chunks import PostgresChunks
from grifo.adapters.postgres.db import connect, migrate
from grifo.adapters.postgres.search import PostgresSearch
from grifo.config import Settings
from grifo.domain.section import Section
from grifo.ports.act_repository import SaveResult
from grifo.ports.search import Hit
from grifo.use_cases.collect_day import collect_day
from grifo.use_cases.index_pending import index_pending
from grifo.use_cases.search import search as search_acts
from grifo.use_cases.search import search_and_judge
from grifo.use_cases.store_zips import store_zips

BRASILIA = ZoneInfo("America/Sao_Paulo")

app = typer.Typer(help="Grifo", no_args_is_help=True)


@app.callback()
def main() -> None:
    """Keeps `grifo <command>` a command group even while there is only one command."""


def parse_day(value: str, now: datetime | None = None) -> date:
    """'today', 'yesterday' or YYYY-MM-DD, counted in Brasília time like the DOU."""
    today = (now or datetime.now(BRASILIA)).astimezone(BRASILIA).date()
    if value == "today":
        return today
    if value == "yesterday":
        return today - timedelta(days=1)
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise typer.BadParameter("use today, yesterday or YYYY-MM-DD") from None


@app.command()
def collect(
    day: Annotated[str, typer.Option(help="today, yesterday or YYYY-MM-DD")] = "today",
    section: Annotated[
        list[Section] | None, typer.Option(help="Repeat to pick sections [default: all]")
    ] = None,
) -> None:
    """Download the day's DOU ZIPs from INLABS."""
    settings = Settings()
    if not settings.inlabs_email or not settings.inlabs_password.get_secret_value():
        typer.echo("Set INLABS_EMAIL and INLABS_PASSWORD in .env", err=True)
        raise typer.Exit(2)
    target = parse_day(day)
    try:
        with InlabsClient(
            settings.inlabs_email, settings.inlabs_password.get_secret_value()
        ) as client:
            client.login()
            results = collect_day(client, target, section or list(Section), settings.data_dir)
    except InlabsError as exc:
        typer.echo(f"INLABS: {exc}", err=True)
        raise typer.Exit(1) from exc
    for r in results:
        typer.echo(f"{target} {r.section:<5} {r.status:<10} {r.size / 1e6:.1f} MB {r.error}")
    _store(settings, sorted((settings.data_dir / "zips" / target.isoformat()).glob("*.zip")))
    if any(r.status == "failed" for r in results):
        raise typer.Exit(1)


@app.command()
def load(
    day: Annotated[
        str | None, typer.Option(help="today, yesterday or YYYY-MM-DD [default: all]")
    ] = None,
) -> None:
    """Save into the database the acts of ZIPs already on disk."""
    settings = Settings()
    folder = settings.data_dir / "zips"
    days = [folder / parse_day(day).isoformat()] if day else sorted(folder.glob("*"))
    total = SaveResult()
    for path in days:
        total += _store(settings, sorted(path.glob("*.zip")), label=path.name)
    typer.echo(f"total: {total.new} new, {total.updated} updated, {total.unchanged} unchanged")


@app.command()
def index(
    max_chunks: Annotated[
        int | None, typer.Option(help="Stop after embedding this many chunks [default: all]")
    ] = None,
) -> None:
    """Split new or changed acts into chunks and embed the chunks, newest days first."""
    from grifo.adapters.embeddings.local import LocalEmbedder

    settings = Settings()
    embedder = LocalEmbedder(
        settings.embedding_model,
        device=settings.embedding_device,
        threads=settings.embedding_threads,
        batch_size=settings.embedding_batch,
    )
    with connect(settings.database_url) as conn:
        migrate(conn)
        chunks = PostgresChunks(conn)
        chunks.ensure_vector_index(embedder.model_name, embedder.dimensions)
        started = time.monotonic()

        def progress(done: int) -> None:
            if done % 1000 < settings.embedding_batch:
                typer.echo(f"{done} chunks embedded, {done / (time.monotonic() - started):.1f}/s")

        acts, embedded = index_pending(
            chunks, embedder, settings.embedding_batch, max_chunks, progress
        )
    typer.echo(f"{acts} acts chunked, {embedded} chunks embedded with {embedder.model_name}")


@app.command()
def search(
    query: Annotated[str, typer.Argument(help="What to look for, in plain Portuguese")],
    limit: Annotated[int, typer.Option(help="How many acts to show (with --judge: to judge)")] = 10,
    since: Annotated[
        str | None, typer.Option(help="Only acts from this day on: today, yesterday or YYYY-MM-DD")
    ] = None,
    judge: Annotated[
        bool, typer.Option(help="Ask the LLM judge which acts really match, and explain them")
    ] = False,
) -> None:
    """Find acts about QUERY by words (BM25) and by meaning (vectors)."""
    from grifo.adapters.embeddings.local import LocalEmbedder

    settings = Settings()
    if judge and not settings.gemini_api_key.get_secret_value():
        typer.echo("Set GEMINI_API_KEY in .env to use --judge", err=True)
        raise typer.Exit(2)
    embedder = LocalEmbedder(
        settings.embedding_model,
        device=settings.embedding_device,
        threads=settings.embedding_threads,
    )
    first_day = parse_day(since) if since else None
    with connect(settings.database_url) as conn:
        index = PostgresSearch(conn)
        if not judge:
            for hit in search_acts(index, embedder, query, limit, first_day):
                _show(hit, " ".join(hit.excerpt.split())[:240])
            return
        with GeminiJudge(
            settings.gemini_api_key.get_secret_value(), settings.judge_model
        ) as gemini:
            try:
                judged = search_and_judge(index, embedder, gemini, query, limit, first_day)
            except GeminiError as exc:
                typer.echo(f"Gemini: {exc}", err=True)
                raise typer.Exit(1) from exc
    for hit, verdict in judged:
        _show(hit, verdict.summary)
    typer.echo(f"\n{len(judged)} relevant among the top {limit} candidates.")


def _show(hit: Hit, text: str) -> None:
    typer.echo(f"\n{hit.day:%d/%m/%Y} {hit.section} · {hit.act_type} · {hit.organ}")
    typer.echo(f"  {hit.title}\n  {text}\n  {hit.url}")


def _store(settings: Settings, zips: list[Path], label: str = "acts") -> SaveResult:
    with connect(settings.database_url) as conn:
        migrate(conn)
        result = store_zips(zips, parse_zip, PostgresActs(conn))
    typer.echo(f"{label}: {result.new} new, {result.updated} updated, {result.unchanged} unchanged")
    return result
