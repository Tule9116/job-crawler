#!/usr/bin/env bash
# Build the image in Cloud Build, deploy the two Cloud Run Jobs and schedule them.
# Run again after every code change.
#   bash infra/03_deploy.sh
source "$(dirname "$0")/config.sh"

TAG="$(date +%Y%m%d-%H%M%S)"
ENV_VARS="GCP_PROJECT_ID=$PROJECT,GCS_BUCKET=$BUCKET,BQ_LOCATION=$BQ_LOCATION,STORAGE=gcs"

echo "== Build $IMAGE:$TAG (in Cloud Build, so the Mac does not build an amd64 image)"
gcloud builds submit "$REPO_DIR" --region="$REGION" --tag="$IMAGE:$TAG"

echo "== Cloud Run Jobs"
# max-retries 0: the HTTP client already retries; re-running a whole crawl would double the load on the sites.
gcloud run jobs deploy jc-crawl --region="$REGION" --image="$IMAGE:$TAG" \
  --args=crawl --service-account="$SA_CRAWLER" --set-env-vars="$ENV_VARS" \
  --tasks=1 --max-retries=0 --task-timeout=3600 --memory=1Gi --cpu=1

gcloud run jobs deploy jc-transform --region="$REGION" --image="$IMAGE:$TAG" \
  --args=transform --service-account="$SA_TRANSFORMER" --set-env-vars="$ENV_VARS" \
  --tasks=1 --max-retries=0 --task-timeout=1800 --memory=1Gi --cpu=1

echo "== Scheduler may start these two jobs, nothing else"
for job in jc-crawl jc-transform; do
  gcloud run jobs add-iam-policy-binding "$job" --region="$REGION" \
    --member="serviceAccount:$SA_SCHEDULER" --role=roles/run.invoker >/dev/null
done

echo "== Cloud Scheduler ($TIME_ZONE)"
schedule() {  # name cron job
  local uri="https://run.googleapis.com/v2/projects/$PROJECT/locations/$REGION/jobs/$3:run"
  local verb=create
  gcloud scheduler jobs describe "$1" --location="$REGION" >/dev/null 2>&1 && verb=update
  gcloud scheduler jobs "$verb" http "$1" --location="$REGION" --schedule="$2" \
    --time-zone="$TIME_ZONE" --uri="$uri" --http-method=POST \
    --oauth-service-account-email="$SA_SCHEDULER" \
    --oauth-token-scope="https://www.googleapis.com/auth/cloud-platform"
}
schedule jc-crawl-daily "$CRAWL_SCHEDULE" jc-crawl
schedule jc-transform-daily "$TRANSFORM_SCHEDULE" jc-transform

echo "Done. Test now:  gcloud run jobs execute jc-crawl --region=$REGION --wait"
