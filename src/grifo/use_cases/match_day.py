from dataclasses import dataclass
from datetime import date

from grifo.ports.indexing import Embedder
from grifo.ports.interests import Interest, InterestRepository, Match
from grifo.ports.judge import Judge
from grifo.ports.search import ActSearch
from grifo.use_cases.search import judge_all, search


@dataclass(frozen=True)
class DayMatches:
    interest: Interest
    judged_now: int  # acts sent to the judge in this run; the rest were judged before
    matches: list[Match]


def match_day(
    interests: InterestRepository,
    index: ActSearch,
    embedder: Embedder,
    judge: Judge,
    day: date,
    limit: int = 20,
) -> list[DayMatches]:
    """For each active interest: search the day's acts, judge the top `limit` not judged yet,
    store every verdict and return the day's relevant acts. Safe to rerun: what was judged is
    not paid for again, and an interest stored before a failure stays stored."""
    results = []
    for interest in interests.active():
        hits = search(index, embedder, interest.description, limit, since=day, until=day)
        done = interests.judged(interest.id, [hit.act_id for hit in hits])
        new = [(hit, rank) for rank, hit in enumerate(hits, 1) if hit.act_id not in done]
        verdicts = judge_all(judge, interest.description, [hit for hit, _ in new])
        interests.save_judgments(
            interest.id,
            judge.model_name,
            [(hit, rank, v) for (hit, rank), v in zip(new, verdicts, strict=True)],
        )
        results.append(DayMatches(interest, len(new), interests.matches(interest.id, day)))
    return results
