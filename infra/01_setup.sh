#!/usr/bin/env bash
# Creates everything the pipeline needs. Safe to run again: existing resources are skipped.
#   bash infra/01_setup.sh
source "$(dirname "$0")/config.sh"

echo "== APIs"
gcloud services enable \
  run.googleapis.com cloudscheduler.googleapis.com cloudbuild.googleapis.com \
  artifactregistry.googleapis.com bigquery.googleapis.com storage.googleapis.com \
  iam.googleapis.com

echo "== Bucket gs://$BUCKET (data lake, bronze kept 30 days)"
if ! gcloud storage buckets describe "gs://$BUCKET" >/dev/null 2>&1; then
  gcloud storage buckets create "gs://$BUCKET" --location="$REGION" \
    --uniform-bucket-level-access --public-access-prevention
fi
gcloud storage buckets update "gs://$BUCKET" --lifecycle-file="$INFRA_DIR/lifecycle.json"

echo "== BigQuery datasets in $BQ_LOCATION"
for ds in "${DATASETS[@]}"; do
  if ! bq --project_id="$PROJECT" show "$PROJECT:$ds" >/dev/null 2>&1; then
    bq --project_id="$PROJECT" --location="$BQ_LOCATION" mk --dataset \
      --description="job-crawler: $ds" "$PROJECT:$ds"
  fi
done

echo "== Artifact Registry repo (keeps the 2 newest images)"
if ! gcloud artifacts repositories describe "$AR_REPO" --location="$REGION" >/dev/null 2>&1; then
  gcloud artifacts repositories create "$AR_REPO" --location="$REGION" \
    --repository-format=docker --description="job-crawler images"
fi
gcloud artifacts repositories set-cleanup-policies "$AR_REPO" --location="$REGION" \
  --policy="$INFRA_DIR/ar_cleanup.json" --no-dry-run

echo "== Service accounts (one per job, least privilege; no keys are ever created)"
for name in jc-crawler jc-transformer jc-scheduler; do
  if ! gcloud iam service-accounts describe "$name@$PROJECT.iam.gserviceaccount.com" >/dev/null 2>&1; then
    gcloud iam service-accounts create "$name" --display-name="job-crawler $name"
  fi
done

echo "== Cloud Build: let the default build account push images and write logs"
PROJECT_NUMBER="$(gcloud projects describe "$PROJECT" --format='value(projectNumber)')"
BUILD_SA="$PROJECT_NUMBER-compute@developer.gserviceaccount.com"
for role in roles/artifactregistry.writer roles/logging.logWriter roles/storage.objectViewer; do
  gcloud projects add-iam-policy-binding "$PROJECT" --member="serviceAccount:$BUILD_SA" \
    --role="$role" --condition=None >/dev/null
done

echo "Done. Next: bash infra/02_grant_access.sh"
