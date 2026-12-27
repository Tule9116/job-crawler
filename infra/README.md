# infra

Everything created in Google Cloud is created by these scripts, so the setup can be read, reviewed and rebuilt. Run them from the repo root, in order. Each one is safe to run again.

| Step | Script | Creates |
|---|---|---|
| 1 | `bash infra/01_setup.sh` | APIs, bucket (bronze deleted after 30 days, never public), 5 BigQuery datasets, Artifact Registry (keeps 2 images), 3 service accounts |
| 2 | `bash infra/02_grant_access.sh [--dry-run]` | Project, bucket and dataset grants (table below) |
| 3 | `bash infra/03_deploy.sh` | Image (Cloud Build), Cloud Run Jobs `jc-crawl` and `jc-transform`, two Cloud Scheduler triggers |

Settings come from `../.env` (see `.env.example`). No service account keys are created: Cloud Run uses the attached account, and your laptop uses `gcloud auth application-default login`.

## Who can do what

| Identity | Bucket | raw | ops | staging | mart | analytics | Project |
|---|---|---|---|---|---|---|---|
| `jc-crawler` | create objects only | write | write | | | | run BigQuery jobs |
| `jc-transformer` | | read | write | write | write | write | run BigQuery jobs |
| `jc-scheduler` | | | | | | | start the 2 Cloud Run jobs |
| `ANALYST_MEMBERS` | | | | | | read | run BigQuery jobs |
| `PII_READER_MEMBERS` | | | | | read | | run BigQuery jobs |
| dataset `analytics` (authorized) | | | | | read (views only) | | |

## Checking it

```bash
# what the grants script would change, without changing anything
bash infra/02_grant_access.sh --dry-run

# dataset ACL
bq show --format=prettyjson "$GCP_PROJECT_ID:mart" | grep -A3 '"role"'

# as the analyst account: allowed, then denied
bq query --use_legacy_sql=false 'select count(*) from analytics.jobs_current'
bq query --use_legacy_sql=false 'select recruiter_email from mart.dim_job limit 1'   # Access Denied
```

## Cost guards

- Budget alert (set in the console, Billing → Budgets): 1 USD, alerts at 50 / 90 / 100 %.
- dbt profile: `maximum_bytes_billed` 1 GB per query.
- Bucket lifecycle: bronze older than 30 days is deleted (~1.6 GB kept).
- Artifact Registry cleanup: 2 newest images.
