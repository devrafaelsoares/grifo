import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Annotated
from zoneinfo import ZoneInfo

import psycopg
import typer

from grifo.adapters.gemini.client import GeminiError, GeminiModel
from grifo.adapters.gemini.contextualizer import GeminiContextualizer
from grifo.adapters.gemini.judge import GeminiJudge
from grifo.adapters.inlabs.client import InlabsClient, InlabsError
from grifo.adapters.inlabs.parser import parse_zip
from grifo.adapters.postgres.acts import PostgresActs
from grifo.adapters.postgres.chunks import PostgresChunks
from grifo.adapters.postgres.db import connect, migrate
from grifo.adapters.postgres.interests import PostgresInterests
from grifo.adapters.postgres.llm_usage import PostgresLlmUsage
from grifo.adapters.postgres.search import PostgresSearch
from grifo.config import Settings
from grifo.domain.section import Section
from grifo.ports.act_repository import SaveResult
from grifo.ports.search import Hit
from grifo.use_cases.collect_day import collect_day
from grifo.use_cases.contextualize_day import contextualize_day
from grifo.use_cases.index_pending import index_pending
from grifo.use_cases.match_day import match_day
from grifo.use_cases.search import search as search_acts
from grifo.use_cases.search import search_and_judge
from grifo.use_cases.store_zips import store_zips

if TYPE_CHECKING:
    from grifo.adapters.embeddings.local import LocalEmbedder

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
    settings = Settings()
    if judge:
        _require_gemini(settings)
    embedder = _query_embedder(settings)
    first_day = parse_day(since) if since else None
    with _database(settings) as conn:
        index = PostgresSearch(conn)
        if not judge:
            for hit in search_acts(index, embedder, query, limit, first_day):
                _show(hit, " ".join(hit.excerpt.split())[:240])
            return
        with _gemini(settings, conn, GeminiJudge, settings.judge_model) as gemini:
            judged = search_and_judge(index, embedder, gemini, query, limit, first_day)
    for hit, verdict in judged:
        _show(hit, verdict.summary)
    typer.echo(f"\n{len(judged)} relevant among the top {limit} candidates.")


interest_app = typer.Typer(help="What people want to follow in the DOU", no_args_is_help=True)
app.add_typer(interest_app, name="interest")


@interest_app.command("add")
def interest_add(
    description: Annotated[str, typer.Argument(help="The interest, in plain Portuguese")],
) -> None:
    """Start following an interest; `grifo match` judges the day's acts for it."""
    with _database() as conn:
        interest_id = PostgresInterests(conn).add(description)
    typer.echo(f"interest {interest_id} added")


@interest_app.command("list")
def interest_list() -> None:
    """The active interests."""
    with _database() as conn:
        for interest in PostgresInterests(conn).active():
            typer.echo(f"{interest.id:>4}  {interest.description}")


@interest_app.command("remove")
def interest_remove(interest_id: Annotated[int, typer.Argument(help="Id from `list`")]) -> None:
    """Stop following an interest. Its past judgments are kept."""
    with _database() as conn:
        removed = PostgresInterests(conn).deactivate(interest_id)
    if not removed:
        typer.echo(f"No active interest {interest_id}", err=True)
        raise typer.Exit(1)
    typer.echo(f"interest {interest_id} removed")


@app.command()
def match(
    day: Annotated[str, typer.Option(help="today, yesterday or YYYY-MM-DD")] = "today",
    limit: Annotated[int, typer.Option(help="Candidates judged per interest")] = 20,
) -> None:
    """Judge the day's acts for every active interest and show the relevant ones."""
    settings = Settings()
    _require_gemini(settings)
    target = parse_day(day)
    embedder = _query_embedder(settings)
    with (
        _database(settings) as conn,
        _gemini(settings, conn, GeminiJudge, settings.judge_model) as gemini,
    ):
        results = match_day(
            PostgresInterests(conn), PostgresSearch(conn), embedder, gemini, target, limit
        )
    for result in results:
        typer.echo(
            f"\n## {result.interest.description}  ({len(result.matches)} relevant, "
            f"{result.judged_now} judged now)"
        )
        for m in result.matches:
            typer.echo(f"\n{m.day:%d/%m/%Y} {m.section} · {m.act_type} · {m.organ}")
            typer.echo(f"  {m.title}\n  {m.summary}\n  {m.url}")
    if not results:
        typer.echo('No interests yet: grifo interest add "..."')


@app.command()
def contextualize(
    day: Annotated[str, typer.Option(help="today, yesterday or YYYY-MM-DD")] = "today",
    max_acts: Annotated[int | None, typer.Option(help="Stop after this many acts")] = None,
) -> None:
    """Have the LLM situate each chunk of the day's long acts; run grifo index after."""
    settings = Settings()
    _require_gemini(settings)
    target = parse_day(day)
    with (
        _database(settings) as conn,
        _gemini(settings, conn, GeminiContextualizer, settings.contextualizer_model) as gemini,
    ):
        acts, chunks = contextualize_day(PostgresChunks(conn), gemini, target, max_acts)
    typer.echo(f"{target}: {chunks} chunks of {acts} acts contextualized; run grifo index")


@app.command()
def usage(days: Annotated[int, typer.Option(help="How many days back")] = 7) -> None:
    """LLM calls and tokens per day (Brasília time), against the daily budget."""
    settings = Settings()
    with _database(settings) as conn:
        rows = PostgresLlmUsage(conn).by_day(days)
    limit = settings.llm_daily_token_limit
    typer.echo(f"daily budget: {limit:,} tokens" if limit else "daily budget: none")
    for day, model, calls, input_tokens, output_tokens, cached_tokens in rows:
        typer.echo(
            f"{day:%d/%m/%Y}  {model}  {calls} calls  "
            f"{input_tokens:,} in + {output_tokens:,} out = {input_tokens + output_tokens:,}"
            + (f"  ({cached_tokens:,} in from cache)" if cached_tokens else "")
        )
    if not rows:
        typer.echo("No LLM calls in this period.")


def _require_gemini(settings: Settings) -> None:
    if not settings.gemini_api_key.get_secret_value():
        typer.echo("Set GEMINI_API_KEY in .env for the LLM judge", err=True)
        raise typer.Exit(2)


@contextmanager
def _gemini[M: GeminiModel](
    settings: Settings, conn: psycopg.Connection, kind: type[M], model: str
) -> Iterator[M]:
    """A Gemini model, under the daily token budget; a Gemini failure
    ends the command with a readable message, not a traceback."""
    with kind(
        settings.gemini_api_key.get_secret_value(),
        model,
        usage=PostgresLlmUsage(conn),
        daily_token_limit=settings.llm_daily_token_limit,
    ) as gemini:
        try:
            yield gemini
        except GeminiError as exc:
            typer.echo(f"Gemini: {exc}", err=True)
            raise typer.Exit(1) from exc


@contextmanager
def _database(settings: Settings | None = None) -> Iterator[psycopg.Connection]:
    with connect((settings or Settings()).database_url) as conn:
        migrate(conn)
        yield conn


def _query_embedder(settings: Settings) -> "LocalEmbedder":
    from grifo.adapters.embeddings.local import LocalEmbedder  # slow import: torch

    return LocalEmbedder(
        settings.embedding_model,
        device=settings.embedding_device,
        threads=settings.embedding_threads,
    )


def _show(hit: Hit, text: str) -> None:
    typer.echo(f"\n{hit.day:%d/%m/%Y} {hit.section} · {hit.act_type} · {hit.organ}")
    typer.echo(f"  {hit.title}\n  {text}\n  {hit.url}")


def _store(settings: Settings, zips: list[Path], label: str = "acts") -> SaveResult:
    with connect(settings.database_url) as conn:
        migrate(conn)
        result = store_zips(zips, parse_zip, PostgresActs(conn))
    typer.echo(f"{label}: {result.new} new, {result.updated} updated, {result.unchanged} unchanged")
    return result
