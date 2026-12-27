"""The crawl stage: sources -> bronze (lake) -> parsed jobs -> raw (BigQuery) + run log.

Each source runs on its own: one source failing or BLOCKED does not stop the others.
A source's jobs are loaded only if every one of its pages parsed, so raw never
holds half a day.
"""

import gzip
import json
import logging
import traceback
import uuid
from datetime import date

from crawler.config import Settings, now_vn, today_vn
from crawler.http import BlockedError, PoliteClient, RobotsDisallowed
from crawler.models import JobPosting, RunResult
from crawler.sources import SOURCES
from crawler.sources.base import ParseError, RawPage, Source
from crawler.storage import Storage, bronze_prefix

log = logging.getLogger(__name__)

CONTENT_TYPES = {"html": "text/html", "json": "application/json"}


def save_bronze(storage: Storage, prefix: str, page: RawPage) -> str:
    path = f"{prefix}page={page.page_no:03d}.{page.ext}.gz"
    return storage.put(path, gzip.compress(page.body), "application/gzip")


def dedupe(jobs: list[JobPosting]) -> list[JobPosting]:
    """Listing order can shift during a crawl, so the same job may appear on two pages."""
    by_id: dict[str, JobPosting] = {}
    for job in jobs:
        by_id.setdefault(job.source_job_id, job)
    return list(by_id.values())


# If the very first pages of a run cannot be parsed, it is probably a block page we did not
# recognise or a full redesign: stop instead of fetching hundreds of useless pages.
MAX_PARSE_FAILURES_BEFORE_ANY_SUCCESS = 3


def crawl_source(source: Source, storage: Storage, run_id: str, run_date: date,
                 enforce_min_jobs: bool = True) -> tuple[RunResult, list[JobPosting]]:
    """Fetch every page into bronze, parse each one, and decide the source's status.

    A ParseError on one page does NOT stop the fetching: the layout may change in the middle of
    a run (a site deploy), and only a complete set of bronze pages lets `reparse` rebuild the
    whole day once the parser is fixed. The day is still FAILED and nothing is loaded.
    BlockedError stops at once: going on would only hammer a site that said no.
    """
    result = RunResult(run_id=run_id, stage="crawl", source=source.name, run_date=run_date,
                       status="FAILED", started_at=now_vn())
    jobs: list[JobPosting] = []
    parse_errors: list[str] = []
    parsed_pages = 0
    stopped_early = False
    prefix = bronze_prefix(source.name, run_date, run_id)
    try:
        for page in source.fetch_pages():
            save_bronze(storage, prefix, page)      # raw first, so a parser bug never loses data
            result.pages += 1
            try:
                jobs.extend(source.parse(page))
                parsed_pages += 1
            except ParseError as exc:
                parse_errors.append(f"page {page.page_no}: {exc}")
                log.warning("%s: %s", source.name, parse_errors[-1])
                if parsed_pages == 0 and len(parse_errors) >= MAX_PARSE_FAILURES_BEFORE_ANY_SUCCESS:
                    stopped_early = True
                    break
        if parse_errors:
            raise ParseError(
                f"{len(parse_errors)} of {result.pages} pages failed to parse"
                + (" (stopped early: no page could be parsed)" if stopped_early else "; bronze kept for reparse")
                + ". First: " + "; ".join(parse_errors[:3]))
        jobs = dedupe(jobs)
        crawled_at = now_vn()
        for job in jobs:
            job.run_id, job.crawled_date, job.crawled_at = run_id, run_date, crawled_at
            job.parser_version = source.parser_version
        if enforce_min_jobs and len(jobs) < source.min_jobs:
            raise ValueError(f"only {len(jobs)} jobs, expected at least {source.min_jobs}")
        result.status, result.rows = "SUCCESS", len(jobs)
    except (BlockedError, RobotsDisallowed) as exc:
        result.status, result.error = "BLOCKED", f"{type(exc).__name__}: {exc}"
        jobs = []
    except Exception as exc:  # noqa: BLE001 - any failure is recorded, then the next source runs
        result.error = f"{type(exc).__name__}: {exc}\n{traceback.format_exc(limit=3)}"[:4000]
        jobs = []
    result.finished_at = now_vn()
    log.info("%s: %s, %d pages, %d jobs%s", source.name, result.status, result.pages,
             result.rows, f" ({result.error.splitlines()[0]})" if result.error else "")
    return result, jobs


def write_parsed_local(settings: Settings, run_date: date, run_id: str, source: str,
                       jobs: list[JobPosting]) -> None:
    """In local mode, keep the parsed rows as JSONL next to bronze so they can be inspected."""
    from pathlib import Path

    path = Path(settings.local_dir) / f"parsed/source={source}/dt={run_date}/run={run_id}/jobs.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for job in jobs:
            fh.write(json.dumps(job.to_row(), ensure_ascii=False) + "\n")


def run(settings: Settings, source_names: list[str], load: bool, max_pages: int | None = None) -> int:
    from crawler.storage import make_storage

    run_id = now_vn().strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:6]
    run_date = today_vn()
    storage = make_storage(settings)
    loader = None
    if load:
        from crawler.load import BigQueryLoader

        if not settings.project_id:
            raise ValueError("Loading to BigQuery needs GCP_PROJECT_ID")
        loader = BigQueryLoader(settings.project_id, settings.bq_location)

    client = PoliteClient(settings.user_agent, settings.delay_seconds)
    pages = max_pages or settings.max_pages
    results: list[RunResult] = []
    for name in source_names:
        source = SOURCES[name](client, pages)
        result, jobs = crawl_source(source, storage, run_id, run_date,
                                    enforce_min_jobs=max_pages is None)
        if result.status == "SUCCESS":
            if settings.storage == "local":
                write_parsed_local(settings, run_date, run_id, name, jobs)
            if loader:
                try:
                    loaded = loader.load_jobs(name, run_date, [job.to_row() for job in jobs])
                    log.info("%s: loaded %d rows into raw.%s_jobs$%s", name, loaded, name, f"{run_date:%Y%m%d}")
                except Exception as exc:  # noqa: BLE001
                    result.status = "FAILED"
                    result.error = f"load: {type(exc).__name__}: {exc}"[:4000]
        results.append(result)

    if loader:
        loader.append_runs([r.to_row() for r in results])
    for r in results:
        print(json.dumps(r.to_row(), ensure_ascii=False))
    return 0 if all(r.status == "SUCCESS" for r in results) else 1
