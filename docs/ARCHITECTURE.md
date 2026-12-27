# Architecture: VN IT Job Market Pipeline

Status: **built, not yet deployed (2026-12-05)**. Sections marked *(decided)* are fixed; the rest can change through a ticket.

## 1. Goal

Crawl public IT job ads from Vietnamese job sites **once a day** and answer:

- How many jobs are active, new and expired each day, per source?
- Which skills, levels, cities and salary ranges are in demand, and how is that changing?
- Is the pipeline itself healthy: what share of daily runs succeed?

The project is also run **like a real team's pipeline over several weeks**: daily checks, incidents, backfills, access requests and stakeholder tickets (section 9).

## 2. Architecture *(decided)*

```mermaid
flowchart LR
    S["TopDev<br/>VietnamWorks"] -->|"crawl job<br/>01:00 daily"| B["GCS data lake<br/>bronze: raw responses"]
    B --> R["BigQuery raw<br/>1 table per source"]
    R -->|"transform job (dbt)<br/>02:00 daily"| ST["staging"]
    ST --> M["mart<br/>facts, SCD2, aggregates"]
    M -->|"authorized views,<br/>contacts masked"| A["analytics"]
    A --> D["Looker Studio"]
    CS["Cloud Scheduler"] -.->|"triggers"| CJ["Cloud Run Jobs<br/>(one Docker image)"]
    CJ -.->|"every run logged"| O["ops.pipeline_runs"]
```

| Layer | Where | Contents |
|---|---|---|
| Bronze (lake) | `gs://<bucket>/bronze/source=<s>/dt=<date>/run=<run_id>/page=NNN.<ext>.gz` | Responses exactly as fetched. Append-only. Deleted after 30 days by a lifecycle rule |
| Raw | BigQuery `raw.topdev_jobs`, `raw.vietnamworks_jobs` | Parsed jobs, same columns for every source, partitioned by `crawled_date` |
| Staging | BigQuery `staging` | Union of sources, cleaned and typed, one row per job per day |
| Mart | BigQuery `mart` | Daily fact, SCD2 history, daily counts, skills, salary, pipeline health |
| Analytics | BigQuery `analytics` | Views for analysts. Recruiter contacts are masked |
| Ops | BigQuery `ops.pipeline_runs` | One row per stage, source and run: status, row count, duration, error |

Why each piece:

- **The lake keeps raw responses.** When a site changes its layout, the parser breaks but the raw files remain. Fix the parser and re-parse those days without crawling again; past job ads cannot be crawled again. Raw files are kept for 30 days to stay inside the 5 GB free tier (TopDev is about 45 MB a day gzipped). Parsed rows are kept in BigQuery for good.
- **BigQuery as the warehouse.** Serverless, and the free tier covers this size: 10 GB storage and 1 TB of queries a month. It has dataset-level IAM and authorized views for section 7.
- **dbt** runs the SQL transforms and tests and gives lineage.
- **Cloud Run Jobs + Cloud Scheduler** run the pipeline in the cloud while the laptop is off. It is the same GCP stack many Vietnamese teams use. One Docker image has two commands: `crawl` and `transform`. A cloud Airflow (Cloud Composer) costs money every hour; Airflow is already shown in the job-ads project.
- **GitHub Actions** only runs CI: unit tests and `dbt parse` on every push.
- **Cost guard:** budget alert at 1 USD. Bucket in `us-central1` (free-tier region), BigQuery datasets in `US`, so loads stay in one location. Artifact Registry keeps only the 2 newest images.

## 3. Sources and crawling rules *(decided)*

Checked on 2026-12-05:

| Source | robots.txt | How data is read | Size |
|---|---|---|---|
| TopDev | `topdev.vn` allows `/jobs/search`; `api.topdev.vn` disallows everything | JSON embedded in the search page (Next.js data), 15 jobs per page | 3,794 jobs, 253 pages |
| VietnamWorks | allows job pages; the search API host `ms.vietnamworks.com` has no robots.txt (404) | The site's own JSON search API, filtered to the IT job function, 50 per page | 568 IT jobs |
| CareerViet | **disallows** `/vi/jobs/*` | — | Excluded |
| ITviec | allows, but answers with a **Cloudflare challenge (403)** | — | Excluded |
| TopCV | allows job pages | the reference project needed a person to drive the browser | Not planned |

**Update 2026-12-20: TopDev retired ([JC-004](tickets/JC-004-retire-topdev-source.md)).** TopDev is merging into Saramin, and `topdev.vn` now returns HTTP 503. The pipeline no longer crawls it, but its history stays in BigQuery and old days can still be re-parsed from the lake.

Rules every source follows (code: `crawler/http.py`):

1. Read `robots.txt` once per host per run, and refuse any URL it disallows.
2. At most one request every 3 seconds per host, one run per day, a page cap per run.
3. The User-Agent names the project and links the repo.
4. Public job ads only: no login, no token.
5. **No anti-bot bypass** (challenge solving, fingerprint hiding, IP rotation). A 403/429 or challenge page makes the source `BLOCKED` for that run: it is logged and skipped, and the other sources continue.
6. Recruiter contact details are kept only when the source shows them publicly (`isShowContact` on VietnamWorks).

Every source implements the same two methods, so adding a source never changes the rest of the pipeline:

```
fetch_pages()   -> iterator of RawPage    # saved to bronze as-is
parse(page)     -> list[JobPosting]       # shared columns, loaded to raw
```

### Prior work

[vietnam-it-job-trends](https://github.com/SonPhatTranDeveloper/vietnam-it-job-trends) is a one-off crawl of 5 sites (3,469 IT jobs) for a market-analysis video. It has no license, so only ideas are reused, not code.

- **Reused:** one module per source with the same output fields; VietnamWorks' JSON search API; dedupe; an IT filter; a README section on reading the numbers. Its findings show what to expect: about 76% of jobs have no salary figure, and the mix of sources changes the totals.
- **Not reused:** browser fingerprint hiding, a logged-in LinkedIn session, pages scraped while a person clicks through them.
- **Where this project differs:** daily runs with history instead of one snapshot; a lake and a warehouse; tests, access control and operations.

## 4. Shared job columns *(decided)*

`source`, `source_job_id`, `title`, `company_id`, `company_name`, `url`, `cities` (ARRAY), `skills` (ARRAY), `job_levels` (ARRAY), `experience`, `contract_type`, `category`, `salary_min`, `salary_max`, `salary_currency`, `is_salary_negotiable`, `published_date`, `expires_date`, `recruiter_name` and `recruiter_email` (**PII**), `run_id`, `crawled_date`, `crawled_at`.

## 5. History: SCD2 from daily snapshots *(decided)*

Every day's crawl is kept as its own partition, so history is **rebuilt from the daily rows** instead of with `dbt snapshot`:

- `fct_job_daily`: one row per job per day it was seen, with a hash of the tracked columns (title, salary, levels, expiry).
- `dim_job_history` (SCD2): consecutive days with the same hash form one version (`valid_from`, `valid_to`, `is_current`). Window functions, gaps-and-islands.
- **New** = first day a job is seen. **Expired** = the first day *that source* was crawled successfully and the job was missing. A day when a source is `BLOCKED` therefore does not expire all of its jobs.

Why not `dbt snapshot`: a snapshot only records the state at the moment it runs. It cannot be backfilled or rebuilt after a bug fix. Rebuilding from daily partitions is idempotent: run it twice and get the same table.

### Duplicates: what is removed, and where

Seeing the same job again tomorrow is **not** a duplicate. It is how we know the job is still open, and the day it is missing is its expiry date. So `raw` keeps one row per job per day on purpose, and each layer removes a different kind of duplicate:

| Case | Where | How |
|---|---|---|
| Same job twice in one crawl (pages shift while new jobs arrive) | `crawler/crawl.py` | Dedupe by `source_job_id` |
| A day crawled or loaded twice | BigQuery load; `stg_jobs` | `WRITE_TRUNCATE` on that day's partition; `QUALIFY row_number()` keeps the latest crawl |
| Same job, same content, next day | `dim_job` (1 row per job); `dim_job_history` | A new SCD2 version only when `attr_hash` changes or the job comes back after a gap |
| **Repost**: same job removed and posted again under a new id | `dim_job.repost_of_job_key`, `is_repost` | `job_fingerprint` = md5(source, company, normalized title, cities). A newer id with the same fingerprint as a job listed in the last 30 days is a repost |

Marts show both views: `new_jobs` vs `new_unique_jobs`, `active_jobs` vs `active_unique_jobs`. Salary and skill figures count unique jobs. The same job on *both* sites is not merged: company names differ between the sites (legal name vs brand), so the match would be unreliable.

### When a site changes its data (schema drift)

| Change | Caught by | Result |
|---|---|---|
| Page no longer recognised (e.g. no job list) | Parser → `ParseError` | Source `FAILED`, nothing loaded |
| A key renamed or removed (e.g. `skills_arr`) | **Data contract**: `required_fields` per source, ≥ 90% of a page's jobs must have each key | `ParseError` instead of silent empty values |
| Key still there but no longer filled | `mart_field_completeness` + dbt warning when a field drops below half its 7-day average | Warning in the morning check |
| Layout changes mid-run (page 21 of 253) | Parse errors are collected; **fetching continues** so bronze holds the whole day | `FAILED`; fix parser, bump `parser_version`, `reparse` |
| First 3 pages all fail | Probably an unrecognised block page | Stop early, no hundreds of useless requests |
| We add a field | `ALLOW_FIELD_ADDITION` on load; dbt `on_schema_change='append_new_columns'` | Old partitions read NULL |

Rules: raw columns are only ever **added** (nullable); never renamed or retyped in place. Every row carries `parser_version`, so it is always known which parser produced it.

## 6. Marts *(built)*

All in `mart`, IT jobs only (`is_it`: every VietnamWorks row; TopDev `job_category_id = 1`):

- `mart_daily_counts`: active / new / expired / reposted per source per day; `is_baseline_day` marks a source's first day, when every job looks new.
- `mart_skill_demand`: active jobs per skill per day, with the share of all active jobs.
- `mart_salary_by_level`: salary quartiles (million VND/month) by level group, last 30 days, only jobs that show a figure. Levels are mapped by the seed `job_level_map.csv`; an unknown level raises a dbt warning.
- `mart_pipeline_health`: final status per day × stage × source, attempts, 7-day success rate, from `ops.pipeline_runs`.

## 7. Access control *(decided: least privilege)*

| Identity | Granted | Cannot |
|---|---|---|
| `jc-crawler` (runs the crawl job) | Create objects in the bucket; edit `raw` and `ops`; run BigQuery jobs | Read, overwrite or delete lake files; touch `staging` / `mart` |
| `jc-transformer` (runs the transform job) | Read `raw` and `ops`; edit `staging`, `mart`, `analytics`; write `ops` | Read the bucket |
| `jc-scheduler` | Start the two Cloud Run jobs | Read any data |
| Analyst (a second Google account) | Read `analytics`; run queries | See `raw`, `staging`, `mart`; see contacts unmasked |
| PII reader | Read `mart` | — |

- `analytics` views are **authorized views**: they read `mart` on behalf of the analyst, who has no access to `mart` itself. Emails are masked as `***@domain` and names reduced to initials (`N.T.L.`). Names matter as much as emails here: VietnamWorks returns a contact name on every job but no email.
- Append-only lake: because the crawler cannot overwrite, each run writes into its own `run=<run_id>` folder.
- No service account keys anywhere. Cloud Run jobs run as their service account; locally, `gcloud auth application-default login`.
- Every grant lives in `infra/` as a script, not only in the console. Proof for the README: the `Access Denied` errors when each identity goes beyond its rights.

## 8. Phases

| Phase | Outcome |
|---|---|
| 0. Setup | GCP project, budget alert, bucket, datasets, service accounts (`infra/`) |
| 1. Local run | Crawl both sources locally into the lake and raw; `dbt build` |
| 2. Deploy | Image built by Cloud Build, two Cloud Run jobs, Cloud Scheduler. **Do this early:** history only starts on the first scheduled day |
| 3. Access control | Analyst account, proof of denials |
| 4. Operations | Weeks of tickets and incidents (section 9) |
| 5. Show | Looker Studio dashboard, README, CV entry |
| Later | LLM extraction of skills/level for new jobs only; Workload Identity Federation for CI deploys; alert on failed runs |

## 9. Running it like a team

- Work arrives as **GitHub Issues**; `docs/tickets/` keeps the templates. Claude plays team lead or analyst: stakeholder requests, access requests, and incidents injected on purpose (schema drift, row-count drop, duplicates, a blocked source).
- **Morning check:** last night's rows in `ops.pipeline_runs`, dbt source freshness, today's counts against yesterday.
- Each incident gets a postmortem in `docs/incidents/YYYY-MM-DD-<name>.md`: what happened, impact, root cause, fix, backfill, prevention.
- Every change goes through a branch and a PR.

## 10. Known limits

- Only jobs seen from the first scheduled day exist. There is no earlier history.
- Cloud Run runs from Google Cloud IP addresses, which a site may block in future. That source then shows as `BLOCKED`.
- TopDev's embedded data format is not a public API. A front-end release can break the parser (expected incident: schema drift).
- The two sources overlap only partly, and their category definitions differ; totals depend on the source mix.
- The transform starts at a fixed time (02:00), not when the crawl finishes. If a crawl runs late, source freshness turns red and the next day catches up.
- USD salaries use one fixed rate (`var('usd_vnd')`); fine for comparing levels, not for exact pay.
- Repost detection is a heuristic: a company that changes the title wording is not caught, and two real openings with identical title and city are counted as one.
