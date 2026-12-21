from concurrent.futures import ThreadPoolExecutor
from datetime import date

from grifo.ports.indexing import Embedder
from grifo.ports.judge import Judge, Verdict
from grifo.ports.search import ActSearch, Hit

# Judging is network-bound (one LLM call per act): a few calls at once, within rate limits.
JUDGE_CONCURRENCY = 8


def search(
    index: ActSearch,
    embedder: Embedder,
    query: str,
    limit: int = 10,
    since: date | None = None,
    until: date | None = None,
) -> list[Hit]:
    """Acts about the query published between since and until (both included), best first."""
    vector = embedder.embed_query(query)
    return index.hybrid(query, vector, embedder.model_name, limit, since, until)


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
    verdicts = judge_all(judge, interest, hits)
    return [(hit, verdict) for hit, verdict in zip(hits, verdicts, strict=True) if verdict.relevant]


def judge_all(judge: Judge, interest: str, hits: list[Hit]) -> list[Verdict]:
    """One verdict per hit, in the same order."""
    with ThreadPoolExecutor(JUDGE_CONCURRENCY) as pool:
        return list(pool.map(lambda hit: judge.judge(interest, hit), hits))
