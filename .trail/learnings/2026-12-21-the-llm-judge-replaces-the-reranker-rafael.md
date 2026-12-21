---
title: "The LLM judge replaces the reranker and calls Gemini over plain REST, not an SDK"
author: Rafael
date: 2026-12-21
branch: main
cost: { minutes: 9, tokens: 73988 }
id: l-38cb6ee2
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
- Relevance is decided by an LLM judge (Gemini Flash-Lite) instead of a cross-encoder reranker: a reranker only reorders, while the judge also drops what does not match and writes the plain-Portuguese summary the product needs. On real data it cut "auditor fiscal da Receita" from 10 noisy hits to 0 (correct: no such exam in the period).
- Gemini is called over REST with httpx (already a dependency), with responseSchema JSON output and temperature 0, rather than adding the google-genai SDK for one endpoint.
- The schema puts "reason" before "relevant" (propertyOrdering) so the model explains before it decides.
## Watch out
- Act text is truncated at 20,000 characters; very long acts (big tables) are judged on their start only.
- Any Gemini failure after retries aborts the whole judged search instead of skipping one act, so an alert never silently misses acts.
In the code:
- src/radar/adapters/gemini/judge.py (GeminiJudge, INSTRUCTIONS, SCHEMA), src/radar/use_cases/search.py search_and_judge (8 calls at a time), radar search --judge.
