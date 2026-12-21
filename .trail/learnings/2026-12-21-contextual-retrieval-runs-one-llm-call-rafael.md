---
title: "Contextual Retrieval runs one LLM call per act, and splits a window in half when the count comes back wrong"
author: Rafael
date: 2026-12-21
branch: main
cost: { minutes: 49, tokens: 321737 }
id: l-22af390c
scope: repo
status: active
src: agent
touches:
  - docs/indexing.md
  - src/grifo/adapters/postgres/chunks.py
  - src/grifo/ports/indexing.py
  - src/grifo/use_cases/index_pending.py
  - tests/test_index_pending.py
  - tests/test_postgres_chunks.py
  - ".env.example"
  - README.md
  - docs/IMPLEMENTATION_PLAN.md
  - docs/architecture.md
---

## Decided
- One Gemini call per act (all its chunks numbered in one prompt, JSON with one context per chunk), not one call per chunk as in Anthropic's article. Measured on 11/12/2026: per chunk would be ~10M tokens/day; per act it was ~2.56M (1,040 acts, 4,171 chunks, ~2,450 tokens per act).
- Acts with more than 30 chunks go in windows of 30.
- When the reply has the wrong number of contexts, ask again for the window in two halves, down to one chunk; only a single chunk with no usable context is an error.
- Each act is stored as soon as its contexts arrive, so a budget stop or Gemini outage keeps the work and a rerun continues.
## Tried and ruled out
- Failing the whole run on one bad reply: the first full run died at act 64 of 1,040 because the model returned 29 contexts for a 30-chunk window of near-identical pesticide registrations.
## Watch out
- My estimate was ~1,000 tokens per act; the real figure was ~2,450. One full day of contextualization goes over the default LLM_DAILY_TOKEN_LIMIT (2M), which the judge shares. That is why it is not in scripts/daily.sh yet.
- Gemini's implicit cache barely helped (~35k of 2.49M input tokens).
- After contextualizing, run `grifo index`: the chunks' embeddings are deleted and must be redone.
In the code: src/grifo/adapters/gemini/contextualizer.py (window, halving), src/grifo/use_cases/contextualize_day.py, PostgresChunks.acts_to_contextualize / set_contexts in src/grifo/adapters/postgres/chunks.py, `grifo contextualize` in src/grifo/cli.py.
