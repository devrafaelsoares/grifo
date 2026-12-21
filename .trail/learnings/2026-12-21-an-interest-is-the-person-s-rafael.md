---
title: "An interest is the person's own phrase, used directly as the search query; every verdict is stored, relevant or not"
author: Rafael
date: 2026-12-21
branch: main
cost: { minutes: 5, tokens: 54909 }
id: l-e9c106b6
scope: repo
status: active
src: agent
touches:
  - ".env.example"
  - src/radar/adapters/gemini/__init__.py
  - src/radar/adapters/gemini/judge.py
  - src/radar/adapters/postgres/search.py
  - src/radar/cli.py
  - src/radar/config.py
  - src/radar/ports/judge.py
  - src/radar/ports/search.py
  - src/radar/use_cases/search.py
  - tests/test_gemini_judge.py
---

## Decided
- An interest is stored as the person's free-text phrase and used as is for the hybrid search. The plan's LLM-generated structured filter (organs, act types, region) was left out: on real data the phrase plus the judge already gave clean results (Dec 11: 10/20 relevant for professor exams, 4/20 for IT purchases, 3/20 for ANEEL tariffs), and the filter adds a second LLM call and a schema to maintain. Revisit if recall on narrow interests turns out poor in the evaluation.
- Every judgment is stored, irrelevant ones included, with the search rank and score: they are the labelled pairs for the evaluation and for training a cheaper judge.
- Matching skips acts already judged for that interest, so reruns and re-matching yesterday cost only new acts. Interests are deactivated, never deleted, so their judgments survive.
## Watch out
- A judgment does not follow later corrections of the same act (content_hash change); a correction published as a new act is judged normally.
In the code:
- migrations/003_interests.sql (interests, judgments), src/radar/use_cases/match_day.py, src/radar/adapters/postgres/interests.py, radar interest add|list|remove, radar match --day; scripts/daily.sh runs match for each collected day.
