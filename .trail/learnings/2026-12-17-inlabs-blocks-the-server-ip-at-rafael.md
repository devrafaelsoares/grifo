---
title: "INLABS blocks the server IP at its firewall after heavy downloading; wait or ask the service desk, never route around it"
author: Rafael
date: 2026-12-17
branch: main
cost: { minutes: 20, tokens: 454038 }
id: l-1d921410
scope: repo
status: active
src: agent
touches:
  - LICENSE
  - README.md
  - pyproject.toml
  - ".github/dependabot.yml"
  - ".github/workflows/ci.yml"
  - ".github/pull_request_template.md"
  - SECURITY.md
  - docs/IMPLEMENTATION_PLAN.md
  - src/radar/cli.py
---

## Decided
- A 403 page "Attack blocked by web application protection" (Check Point CloudGuard WAF) on every INLABS URL, home page included, means the firewall blocked this machine's IP. It is not a credential problem, even though login then gets no session cookie.
- Do not evade it (proxies, other IPs, browser cookies): wait for the block to lift, or ask the INLABS service desk, quoting the Incident Id from the block page.
## Watch out
- It showed up on 2026-12-17, after the 4-month backfill and a nightly backfill of 5 days. Keep collection to the daily job (yesterday + today, once a day) and spread any large backfill over days.
- The daily job keeps going when a collect fails, so a block shows up only in the log.
In the code:
- src/radar/adapters/inlabs/client.py login() raises InlabsError mentioning "firewall" on HTTP 403.
- scripts/daily.sh runs from cron at 12:00 CET (08:00 Brasília); log in data/daily.log.
