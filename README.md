# VN IT Job Market Pipeline

> Collecting data since 2026-12-06: 16 crawl days as of 2026-12-31, ~500 active jobs tracked per day.
> Runs on my laptop with `run_daily.sh` for now; the Cloud Run + Cloud Scheduler deploy is scripted in `infra/` and is the next step.

A daily pipeline that collects public IT job ads from Vietnamese job sites (VietnamWorks; TopDev was retired on 2026-12-20, see JC-004) into a data lake (GCS) and a data warehouse (BigQuery). It tracks active, new, reposted and expired jobs over time, keeps a full SCD2 history, and masks recruiter contacts for analysts. It is run like a team pipeline, with tickets, incidents and postmortems.

**Stack:** Python · Google Cloud Storage · BigQuery · dbt · Cloud Run Jobs · Cloud Scheduler · GitHub Actions (CI) · Looker Studio

![Looker Studio dashboard: new and active jobs per day, top skills, salary by level](docs/images/dashboard.png)
```
Cloud Scheduler 01:00 ─▶ Cloud Run job "crawl" ─▶ GCS bronze (raw pages, gzip) ─▶ BigQuery raw
Cloud Scheduler 02:00 ─▶ Cloud Run job "transform" ─▶ dbt: staging ─▶ mart (SCD2, marts) ─▶ analytics (masked views)
every stage ─▶ ops.pipeline_runs
```

## Layout

| Folder | Contents |
|---|---|
| `crawler/` | Polite HTTP client (robots.txt, 3 s delay, BLOCKED detection), one adapter per source, lake storage, BigQuery loader, CLI |
| `dbt/` | `stg_jobs` → `fct_job_daily` → `dim_job_history` (SCD2), `dim_job` (reposts), 4 marts, `analytics` views, tests |
| `infra/` | GCP setup, access grants and deploy as scripts |
| `.github/workflows/` | CI: pytest + `dbt parse` |
| `tests/` | Parser, robots.txt and crawl-status tests on saved sample pages (no network) |
| `docs/tickets/`, `docs/incidents/` | Work requests and postmortems |

## Run it locally

```bash
python3.11 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/pytest -q

# a small crawl into ./data, no cloud needed
STORAGE=local .venv/bin/python -m crawler crawl --max-pages 2 --no-load

# with a GCP project in .env and `gcloud auth application-default login`
.venv/bin/python -m crawler crawl          # lake + raw
.venv/bin/python -m crawler transform      # dbt build + source freshness
.venv/bin/python -m crawler reparse --source topdev --date 2026-12-05   # rebuild a day from the lake
```

### Without billing: BigQuery sandbox

The lake stays in `./data` and BigQuery runs in the free sandbox. Set `GCP_PROJECT_ID`, leave
`GCS_BUCKET` empty and set `BQ_SANDBOX=true` in `.env`, then:

```bash
bash infra/00_sandbox_setup.sh   # creates the five datasets
bash run_daily.sh                # crawl + transform; run it by hand each morning
```

Sandbox limits: no DML (so `fct_job_daily` is rebuilt as a full table), and tables and partitions
expire after 60 days. Enabling billing removes both; then follow the deploy steps below.

Deploying: see [infra/README.md](infra/README.md).

## Crawling rules

Only public listing pages, at most one request every 3 seconds per host, once a day, following each site's robots.txt (with wildcard support). A source that answers with a block page or a challenge is recorded as `BLOCKED` and skipped: the crawler never tries to get around anti-bot protection. Recruiter contacts are kept only when the site shows them publicly, and are masked in the analyst layer.
