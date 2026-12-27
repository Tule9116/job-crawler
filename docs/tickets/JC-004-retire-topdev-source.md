# JC-004: Retire the TopDev source (topdev.vn is merging into Saramin)

- **From:** daily run (`crawl exit=1` on 2026-12-21) + news check
- **Type:** bug / source change
- **Opened:** 2026-12-21
- **Closed:** 2026-12-27
- **Deadline:** before the morning run of **2026-12-22/23**. After that, `dbt source freshness` turns
  `raw.topdev_jobs` into an error (see "Why it is urgent") and `transform` starts failing too.

## Request
On 2026-12-21 the daily run and a manual rerun both ended with:

```
topdev: BLOCKED, 0 pages, 0 jobs (BlockedError: https://topdev.vn/robots.txt returned 503)
```

This is not a short outage like JC-002:
- TopDev's own about page now says "About Saramin". It also says TopDev **merges into Saramin
  Vietnam from mid-December 2026** (checked 2026-12-21: https://topdev.vn/about-us).
- `https://topdev.vn/` answers 503 or drops the TLS connection. It does **not** redirect to saramin.vn.
- `https://saramin.vn/robots.txt` answers 200 with `Allow: /` (checked once, 2026-12-21).

The last good TopDev day is **2026-12-20** (59 active IT jobs). Its successful crawl days were
06, 13, 14, 15, 18 and 20 December. That history stays in BigQuery and must be kept.

### Why it is urgent
`dbt/models/staging/_sources.yml` sets freshness for every raw table: `warn_after` 26 h and
`error_after` 50 h. `crawler/transform.py` marks the run `FAILED` when `dbt source freshness` fails.
So about two days after the last TopDev load, `transform exit=1` every morning, although VietnamWorks
is fine. A red pipeline every day teaches everyone to ignore red.

### What already works (no change needed)
A `BLOCKED` day is not a successful crawl day (`int_source_days`), so TopDev jobs are **not** all
marked expired. The history is safe.

### What is wrong if we do nothing
1. `run_daily.sh` ends with `crawl exit=1` every day, and `transform exit=1` from about 2026-12-23.
2. TopDev jobs that were active on 2026-12-20 keep `expired_date = NULL` forever. There will never be
   another successful TopDev day to expire them, so `analytics.jobs_current` keeps showing them as
   "open" jobs.
3. README and ARCHITECTURE still describe TopDev as a live source.

## Acceptance criteria
- [x] A plain `crawl` (no `--sources`) crawls VietnamWorks only. No new TopDev rows appear in
      `ops.pipeline_runs`.
- [x] `reparse --source topdev --date 2026-12-20` still works. Old bronze files can still be parsed,
      and the TopDev parser tests still pass.
- [x] `dbt source freshness` no longer checks `raw.topdev_jobs`. `vietnamworks_jobs` is still checked.
- [x] `analytics.jobs_current` no longer lists TopDev jobs as open. `mart_daily_counts` keeps the
      TopDev rows up to 2026-12-20 (history is not deleted).
- [x] README and `docs/ARCHITECTURE.md` say TopDev was retired on 2026-12-20, and why.
- [x] `pytest` passes, and the next `run_daily.sh` ends with `crawl exit=0  transform exit=0`.

## Plan

### Decision: retire, do not delete
- Keep the `TopDev` class, its tests, `raw.topdev_jobs` and all marts history. Past job ads cannot be
  crawled again, so this data is worth more now than before.
- Stop crawling it by default. Keep it in the registry so `reparse` still accepts it.
- **Do not fake expiry.** We do not know that those 59 jobs closed on 2026-12-20. We only know that we
  stopped watching. So `expired_date` stays NULL, and "current" views filter by source status instead.
  (Rejected: setting `expired_date = 2026-12-21` for all of them. That would add a fake spike of
  59 expired jobs to the trend.)

### Step 1: crawler, stop the default crawl (`crawler/sources/__init__.py`, `crawler/__main__.py`)
- In `sources/__init__.py`, next to `SOURCES`, add a set of retired names, e.g.
  `RETIRED = {"topdev"}`, and `ACTIVE = [n for n in SOURCES if n not in RETIRED]`.
- In `__main__.py`, change the `--sources` default from all `SOURCES` to `ACTIVE`. Leave the
  `unknown` check and `reparse`'s `choices=list(SOURCES)` as they are, so topdev is still a known name.
- If someone runs `crawl --sources topdev` by hand, log a warning that the source is retired. Then let
  it run (it will just fail). Do not block it.
- Test (`tests/`): `ACTIVE` does not contain `"topdev"` and `SOURCES` still does.

### Step 2: dbt freshness (`dbt/models/staging/_sources.yml`)
- Turn freshness off for one table only. Under `topdev_jobs`, add
  `config: {freshness: null}`. Then run `dbt source freshness`: it should list 1 source, not 2.
- Update the table description to say "retired 2026-12-20, historical only".

### Step 3: source status in the marts (`dbt/dbt_project.yml` + models)
- Add a var for the retired sources, a plain list like `topdev_it_categories`:
  `retired_sources: ["topdev"]`. Put the retirement date (2026-12-20) in a comment next to it.
  (Changed 2026-12-22: the plan first said a dict with the date. A list is simpler to use in SQL, and
  no model needs the date.)
- `analytics/jobs_current.sql`: exclude jobs whose source is in `retired_sources`.
  (Alternative: keep them and add a column `source_status = 'retired'`. Choose one, write the choice here.)
- `mart_daily_counts` needs no change. TopDev rows simply stop at 2026-12-20. Check that
  `warn_active_jobs_drop` does not fire: it compares a day with that source's previous day, and TopDev
  has no new days.
- `stg_jobs.sql` and the `accepted_values [topdev, vietnamworks]` test stay. Old rows still say `topdev`.

### Step 4: docs
- README line 5 ("two Vietnamese job sites") and the sources table in `docs/ARCHITECTURE.md`
  section 3: mark TopDev as retired on 2026-12-20 (merged into Saramin), history kept.
- Change the `reparse --source topdev` examples (README line 38, `__main__.py` docstring) to a date
  that has bronze files, or to vietnamworks.

### Step 5: check
1. `pytest`
2. `.venv/bin/python -m crawler crawl --help`: the default shows only vietnamworks.
3. `bash run_daily.sh`: `crawl exit=0  transform exit=0`, and the freshness block lists only
   `raw.vietnamworks_jobs`.
4. `bq query`: `ops.pipeline_runs` has no topdev row for the new run date, and `analytics.jobs_current`
   has no `source = 'topdev'`.

### Out of scope (follow-up tickets)
- **JC-005: add Saramin as a source.** Before any code, check:
  1. the Terms of Use allow automated reading;
  2. robots.txt still allows the job pages;
  3. there is an IT filter;
  4. how the data is served (embedded JSON like TopDev, or an API like VietnamWorks).
  Then write `crawler/sources/saramin.py` with the same two methods as the other sources. Saramin
  job ids are new ids: they are **not** the same jobs as TopDev rows, so no history is joined across.
- **JC-002** stays open. A 5xx on robots.txt should still be retried and reported as `FAILED`, for any
  source.

## Done
- Crawl: default is now VietnamWorks only. `run_daily.sh` on 2026-12-22: `crawl exit=0  transform exit=0`.
- Freshness: `Finished running 1 source` (topdev no longer checked).
- `analytics.jobs_current`: only `vietnamworks 544 jobs`. `mart_daily_counts` keeps topdev up to 2026-12-20 (6 days).
- Reparse: first FAILED (`invalid choice: 'topdev'`, because `__main__.py` used `ACTIVE`). Fixed to `SOURCES`,
  then `Replaced raw.topdev_jobs$20261220 with 59 rows`. Same bug fixed in the `crawl` source check.
- Tests: `30 passed` (new: `tests/test_sources.py`, incl. a regression test for reparse).
- Docs: README, ARCHITECTURE and `_sources.yml` say TopDev retired on 2026-12-20 (merging into Saramin, HTTP 503).