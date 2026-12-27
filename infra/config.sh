# Shared settings for the infra scripts. Real values come from ../.env (never committed).
# Usage: sourced by the other scripts, not run directly.
set -euo pipefail

INFRA_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(dirname "$INFRA_DIR")"

if [[ -f "$REPO_DIR/.env" ]]; then
  set -a; source "$REPO_DIR/.env"; set +a
fi

: "${GCP_PROJECT_ID:?Set GCP_PROJECT_ID in .env}"
: "${GCS_BUCKET:?Set GCS_BUCKET in .env}"

PROJECT="$GCP_PROJECT_ID"
REGION="${GCP_REGION:-us-central1}"          # bucket, Cloud Run, Scheduler, Artifact Registry
BQ_LOCATION="${BQ_LOCATION:-US}"             # BigQuery datasets (US multi-region, free tier)
BUCKET="$GCS_BUCKET"
AR_REPO="job-crawler"
IMAGE="$REGION-docker.pkg.dev/$PROJECT/$AR_REPO/job-crawler"
DATASETS=(raw staging mart analytics ops)

SA_CRAWLER="jc-crawler@$PROJECT.iam.gserviceaccount.com"
SA_TRANSFORMER="jc-transformer@$PROJECT.iam.gserviceaccount.com"
SA_SCHEDULER="jc-scheduler@$PROJECT.iam.gserviceaccount.com"

TIME_ZONE="Asia/Ho_Chi_Minh"
CRAWL_SCHEDULE="${CRAWL_SCHEDULE:-0 1 * * *}"         # 01:00 Vietnam time
TRANSFORM_SCHEDULE="${TRANSFORM_SCHEDULE:-0 2 * * *}" # 02:00, after the crawl (~15 min)

gcloud config set project "$PROJECT" >/dev/null 2>&1
