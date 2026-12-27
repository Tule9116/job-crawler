#!/usr/bin/env bash
# Grants each identity only what it needs. Safe to run again.
#   bash infra/02_grant_access.sh
source "$(dirname "$0")/config.sh"

bind_project() {  # member role
  gcloud projects add-iam-policy-binding "$PROJECT" --member="$1" --role="$2" \
    --condition=None >/dev/null && echo "project  $2  $1"
}

echo "== Project level: run BigQuery jobs (queries, loads). Data access is per dataset below."
bind_project "serviceAccount:$SA_CRAWLER" roles/bigquery.jobUser
bind_project "serviceAccount:$SA_TRANSFORMER" roles/bigquery.jobUser
for m in ${ANALYST_MEMBERS//,/ } ${PII_READER_MEMBERS//,/ }; do
  bind_project "$m" roles/bigquery.jobUser
done

echo "== Bucket: the crawler can only CREATE objects (no read, overwrite or delete)"
gcloud storage buckets add-iam-policy-binding "gs://$BUCKET" \
  --member="serviceAccount:$SA_CRAWLER" --role=roles/storage.objectCreator >/dev/null
echo "bucket   roles/storage.objectCreator  $SA_CRAWLER"

echo "== BigQuery datasets"
PY="$REPO_DIR/.venv/bin/python"; [[ -x "$PY" ]] || PY=python3
"$PY" "$INFRA_DIR/grant_access.py" "$@"

echo "Done. Next: bash infra/03_deploy.sh"
