---
title: Folder and file names are in English; plan and docs text stay in Portuguese
author: Soares
date: 2026-12-13
cost: { minutes: 1, tokens: 1345 }
id: l-94662c25
scope: repo
status: active
src: agent
---

## Decided
- Every folder and file name in the repo is in English (user's call on 2026-12-13, for a professional, shareable codebase). The text of the docs stays in Portuguese.
- Package layout follows Ports & Adapters: `domain/`, `ports/`, `adapters/<tech>/`, `use_cases/`. Use cases only import ports; httpx, SQL, ML models and LLM SDKs live only under `adapters/`.

In the code:
- `docs/IMPLEMENTATION_PLAN.md` (renamed from PLANO_IMPLEMENTACAO.md); its repo-structure section lists the English names.
- `pyproject.toml` packages `src/radar`, with `src/radar/domain`, `src/radar/ports`, `src/radar/use_cases`, `src/radar/adapters/inlabs`.
- Use case modules planned as collect_day, index_day, search, create_interest, run_matcher, send_alerts.

## Watch out
- Code identifiers (class names such as Ato/Trecho, env vars such as INLABS_SENHA) were still Portuguese in the plan when this was decided; check with the user before mixing languages inside code.
