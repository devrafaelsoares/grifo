---
title: "INLABS signals a missing file with a redirect, not a 404, and its firewall rejects DO3E"
author: Soares
date: 2026-12-13
cost: { minutes: 25, tokens: 76358 }
id: l-a3aa09c2
scope: repo
status: active
src: agent
touches:
  - tests/test_inlabs_client.py
  - src/radar/adapters/inlabs/client.py
  - tests/test_collect_day.py
  - tests/test_cli.py
---

## Decided
- A section that was not published (weekends, no extra edition) comes back as HTTP 302 to `index.php?p=`, with an empty body. The official script expects 404; we treat both as "not published".
- No session (or an expired one) comes back as 302 to `acessar.php`. Only that redirect triggers a new login.
- Every DO3E request (checked for 2026-12-10 and 2026-12-11, logged in, after a pause) returns 200 with the firewall page "Request Rejected" and a support ID. We raise an error for that section and keep collecting the others; we do not log in again or try to get around the firewall.

In the code:
- `InlabsClient.download` in src/radar/adapters/inlabs/client.py
- `collect_day` in src/radar/use_cases/collect_day.py records the section as "failed" and moves on; `radar collect` exits 1 when any section failed.

## Tried and ruled out
- Treating any non-ZIP response as an expired session: on a Saturday it logged in again and then aborted the whole day on DO1.

## Watch out
- Don't follow redirects in the httpx client: the redirect target is the only thing that tells "not published" from "logged out".
- If DO3E matters later, ask the Imprensa Nacional service desk (centraldeservicosti.in.gov.br) with the support ID, instead of changing headers to slip past the firewall.
