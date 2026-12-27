#!/usr/bin/env bash
# Manual daily run while there is no Cloud Scheduler (sandbox / local mode).
# Crawl first; transform runs even if one source failed, so the healthy source still updates.
#   bash run_daily.sh
set -uo pipefail
cd "$(dirname "$0")"

PY=".venv/bin/python"
[[ -x "$PY" ]] || PY="python3"

"$PY" -m crawler crawl;     crawl_rc=$?
"$PY" -m crawler transform; transform_rc=$?

echo "crawl exit=$crawl_rc  transform exit=$transform_rc  (0 = OK)"
exit $(( crawl_rc || transform_rc ))
