#!/usr/bin/env bash
# Daily job: collect the DOU, index it and judge each day's acts for every interest.
# Run from cron once a day, after INLABS publishes.
# Collects yesterday as well, to pick up extra editions published after the previous run.
#   cron:     0 12 * * * /var/www/farol-dou/scripts/daily.sh   (12:00 CET = 08:00 Brasília)
#   backfill: scripts/daily.sh 2026-12-12 2026-12-13 ...
#   follow:   tail -f data/daily.log
set -uo pipefail
cd "$(dirname "$0")/.."
mkdir -p data
exec >> data/daily.log 2>&1 9> data/daily.lock
flock -n 9 || { echo "$(date -Is) previous run still going; skipping"; exit 0; }
echo "$(date -Is) start"
days=("$@")
[[ $# -eq 0 ]] && days=(yesterday today)
for d in "${days[@]}"; do
  # A failed section (DO3E is often blocked by the INLABS firewall) must not stop the rest.
  .venv/bin/grifo collect --day "$d" || echo "$(date -Is) collect $d had failures"
done
PYTHONUNBUFFERED=1 nice -n 10 .venv/bin/grifo index || { echo "$(date -Is) index failed"; exit 1; }
# Only acts not judged yet go to the LLM, so matching yesterday again costs only its extra editions.
for d in "${days[@]}"; do
  .venv/bin/grifo match --day "$d" || { echo "$(date -Is) match $d failed"; exit 1; }
done
echo "$(date -Is) done"
