#!/usr/bin/env bash
# Chunk and embed every pending act, detached from the terminal. Safe to rerun: indexing only
# picks up what is still missing, so after a crash or a reboot it resumes where it stopped.
#   start:  scripts/index-background.sh
#   follow: tail -f data/index.log
#   stop:   kill "$(cat data/index.pid)"
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p data
if [[ -f data/index.pid ]] && kill -0 "$(cat data/index.pid)" 2>/dev/null; then
  echo "already running (pid $(cat data/index.pid)); follow with: tail -f data/index.log"
  exit 1
fi
setsid nohup bash -c '
  until PYTHONUNBUFFERED=1 nice -n 10 .venv/bin/grifo index; do
    echo "$(date -Is) index stopped with an error; retrying in 60 s"
    sleep 60
  done
  echo "$(date -Is) done"
' >> data/index.log 2>&1 < /dev/null &
echo $! > data/index.pid
echo "started (pid $!); follow with: tail -f data/index.log"
