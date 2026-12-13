---
title: "bge-m3 and bge-reranker-v2-m3 are too slow to run on this shared server's CPU"
author: Soares
date: 2026-12-13
cost: { minutes: 41, tokens: 50482 }
id: l-a8555565
scope: repo
status: active
src: agent
touches:
  - tests/test_chunking.py
  - tests/test_postgres_chunks.py
---

## Tried and ruled out
- Local `BAAI/bge-m3` embeddings via sentence-transformers on this VPS: 0.13 chunks/s at batch 8 (0.02 at batch 1) for ~566-token chunks, measured 2026-12-13. That is ~8 s per chunk: about a month for the 348k-chunk backfill and ~9 h for one day (~4k chunks). Script: scratch speed test with 16 real chunks from `acts`.
- `bge-reranker-v2-m3` has the same size, so reranking 150 candidates per query would take minutes. Not viable here either.

## Why
- The server is a shared 18-vCPU AMD EPYC VM with load average 30-40 from other tenants' services. Raw torch matmul reaches only ~90 GFLOPS with 18 threads and ~180 with 8: more threads make it slower under that contention.

## Watch out
- If a local model is used anyway, set torch threads to ~8, not the default 18.
- CPU-only torch is pinned in `pyproject.toml` (pytorch-cpu index); the default wheel pulls several GB of CUDA.
- Options still open: a small local model (multilingual-e5-small, 384 dims) or Gemini embeddings (`gemini-embedding-001`, `gemini-embedding-2` are enabled on the project key). Decide before `src/radar/adapters/postgres/migrations/002_chunks.sql` dimension (halfvec(1024)) is final.
