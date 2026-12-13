---
title: "Database access is plain psycopg with numbered SQL migrations, not SQLAlchemy or Alembic"
author: Soares
date: 2026-12-13
cost: { minutes: 1, tokens: 2887 }
id: l-5250d1a8
scope: repo
status: active
src: agent
---

## Decided
- Talk to Postgres with psycopg 3 directly. Schema changes are numbered files in `src/radar/adapters/postgres/migrations/` (001_acts.sql, ...), applied in name order by `migrate()` in `src/radar/adapters/postgres/db.py`, which records them in `schema_migrations`. Every command that touches the database calls `migrate()` first.
- Why: all SQL here is Postgres-specific (pg_search BM25, pgvector, ON CONFLICT, COPY), so an ORM or Alembic adds a dependency and hides nothing. The implementation plan originally said SQLAlchemy + Alembic; it was updated.
- `PostgresActs.save` in `src/radar/adapters/postgres/acts.py` COPYs a batch into a temp table and runs one INSERT ... ON CONFLICT (inlabs_id) DO UPDATE ... WHERE content_hash differs RETURNING (xmax = 0). The whole 4-month backfill (217k acts) loads in under 3 minutes.

## Watch out
- DISTINCT ON (inlabs_id) in that upsert is required: the same act twice in one batch makes ON CONFLICT fail with "cannot affect row a second time".
- pg_search stems before it folds accents: "licitações" and "licitação" both give `licit`, but unaccented "licitacoes" gives `licitaco`. Index text keeps its accents; queries without accents miss in BM25 and rely on vector search.
- `Act.day` is the publication date inside the XML (pubDate), not the folder the ZIP was requested under.
