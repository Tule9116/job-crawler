# Incident YYYY-MM-DD: <name>

| | |
|---|---|
| Detected | <time, by what: freshness / test / pipeline_runs / a person> |
| Impact | <which tables and days were wrong or missing> |
| Status | resolved / monitoring |

## Timeline
- HH:MM ...

## Root cause
<why it happened, not just what>

## Fix
<code change + PR>

## Backfill
<e.g. `python -m crawler reparse --source topdev --date ...` then `dbt build --select fct_job_daily+ --full-refresh`>

## Prevention
<test, alert or check added so it is caught earlier next time>
