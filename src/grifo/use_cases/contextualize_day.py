from concurrent.futures import ThreadPoolExecutor
from datetime import date

from grifo.ports.contextualizer import ContextRepository, Contextualizer

# One LLM call per act (or per window of a long act): network-bound, a few at a time.
CONCURRENCY = 8


def contextualize_day(
    repo: ContextRepository,
    contextualizer: Contextualizer,
    day: date,
    max_acts: int | None = None,
    batch: int = 64,
) -> tuple[int, int]:
    """Give every chunk of the day's multi-chunk acts an LLM context (Contextual Retrieval).

    Each act is stored as soon as its contexts arrive, so a failure (budget, Gemini down) keeps
    what was done and a rerun continues. Returns (acts, chunks) contextualized.
    """
    acts_done = chunks_done = 0
    with ThreadPoolExecutor(CONCURRENCY) as pool:
        while max_acts is None or acts_done < max_acts:
            limit = batch if max_acts is None else min(batch, max_acts - acts_done)
            acts = repo.acts_to_contextualize(day, limit)
            if not acts:
                break
            replies = pool.map(
                lambda a: contextualizer.contextualize(a[1], [text for _, text in a[2]]), acts
            )
            # Written here, in one thread: the database connection is shared.
            for (_, _, chunks), contexts in zip(acts, replies, strict=True):
                repo.set_contexts(
                    [(chunk_id, c) for (chunk_id, _), c in zip(chunks, contexts, strict=True)]
                )
                acts_done += 1
                chunks_done += len(chunks)
    return acts_done, chunks_done
