from concurrent.futures import ThreadPoolExecutor
from datetime import date

from grifo.ports.indexing import Embedder
from grifo.ports.judge import Judge, Verdict
from grifo.ports.search import ActSearch, Hit

# Judging is network-bound (one LLM call per act): a few calls at once, within rate limits.
JUDGE_CONCURRENCY = 8


def search(
    index: ActSearch, embedder: Embedder, query: str, limit: int = 10, since: date | None = None
) -> list[Hit]:
    """Acts about the query, best first."""
    return index.hybrid(query, embedder.embed_query(query), embedder.model_name, limit, since)


def search_and_judge(
    index: ActSearch,
    embedder: Embedder,
    judge: Judge,
    interest: str,
    limit: int = 20,
    since: date | None = None,
) -> list[tuple[Hit, Verdict]]:
    """The candidates (up to `limit`) the judge finds relevant to the interest, in search order."""
    hits = search(index, embedder, interest, limit, since)
    with ThreadPoolExecutor(JUDGE_CONCURRENCY) as pool:
        verdicts = list(pool.map(lambda hit: judge.judge(interest, hit), hits))
    return [(hit, verdict) for hit, verdict in zip(hits, verdicts, strict=True) if verdict.relevant]
