#!/usr/bin/env bash
# Local mode before billing is enabled: bronze stays in ./data, BigQuery runs in the free sandbox.
# Creates only the BigQuery datasets (no bucket, Cloud Run, Scheduler or service accounts).
# Safe to run again. When billing is enabled later, run 01_setup.sh as usual.
#   bash infra/00_sandbox_setup.sh
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [[ -f "$REPO_DIR/.env" ]]; then
  set -a; source "$REPO_DIR/.env"; set +a
fi
: "${GCP_PROJECT_ID:?Set GCP_PROJECT_ID in .env}"
BQ_LOCATION="${BQ_LOCATION:-US}"

gcloud config set project "$GCP_PROJECT_ID" >/dev/null 2>&1
gcloud services enable bigquery.googleapis.com

for ds in raw staging mart analytics ops; do
  if ! bq --project_id="$GCP_PROJECT_ID" show "$GCP_PROJECT_ID:$ds" >/dev/null 2>&1; then
    bq --project_id="$GCP_PROJECT_ID" --location="$BQ_LOCATION" mk --dataset \
      --description="job-crawler: $ds" "$GCP_PROJECT_ID:$ds"
  fi
done

echo "Done. Datasets:"
bq --project_id="$GCP_PROJECT_ID" ls 2>/dev/null
echo "Next: python -m crawler crawl --max-pages 2   (small test run)"
