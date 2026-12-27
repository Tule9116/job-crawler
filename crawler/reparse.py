"""Backfill: parse a past day again from the lake, without crawling.

Use after fixing a parser: the bronze pages of that day are read back, parsed with
the new code, and the day's partition in raw is replaced (idempotent).
"""

import gzip
import logging
import re
from datetime import date, datetime

from crawler.config import VN_TZ, Settings, now_vn
from crawler.crawl import dedupe
from crawler.models import RunResult
from crawler.sources import SOURCES
from crawler.sources.base import RawPage
from crawler.storage import make_storage

log = logging.getLogger(__name__)
_PAGE_RE = re.compile(r"page=(\d+)\.(\w+)\.gz$")


def run(settings: Settings, source_name: str, run_date: date, run_id: str | None, load: bool) -> int:
    storage = make_storage(settings)
    paths = storage.list(f"bronze/source={source_name}/dt={run_date.isoformat()}/")
    runs = sorted({p.split("run=")[1].split("/")[0] for p in paths if "run=" in p})
    if not runs:
        raise SystemExit(f"No bronze files for {source_name} on {run_date}")
    run_id = run_id or runs[-1]
    page_paths = sorted(p for p in paths if f"/run={run_id}/" in p and _PAGE_RE.search(p))
    log.info("Reparsing %d pages of %s %s run=%s", len(page_paths), source_name, run_date, run_id)

    source = SOURCES[source_name](client=None, max_pages=0)
    jobs = []
    for path in page_paths:
        page_no, ext = _PAGE_RE.search(path).groups()
        page = RawPage(int(page_no), path, gzip.decompress(storage.get(path)), ext)
        jobs.extend(source.parse(page))
    jobs = dedupe(jobs)

    crawled_at = datetime.strptime(run_id[:15], "%Y%m%dT%H%M%S").replace(tzinfo=VN_TZ)
    for job in jobs:
        job.run_id, job.crawled_date, job.crawled_at = run_id, run_date, crawled_at
        job.parser_version = source.parser_version      # the NEW parser that rebuilt this day
    log.info("%s: %d jobs after dedupe", source_name, len(jobs))

    if load:
        from crawler.load import BigQueryLoader

        loader = BigQueryLoader(settings.project_id, settings.bq_location)
        started = now_vn()
        loaded = loader.load_jobs(source_name, run_date, [job.to_row() for job in jobs])
        loader.append_runs([RunResult(run_id=run_id, stage="reparse", source=source_name, run_date=run_date,
                                      status="SUCCESS", started_at=started, finished_at=now_vn(),
                                      pages=len(page_paths), rows=loaded).to_row()])
        log.info("Replaced raw.%s_jobs$%s with %d rows", source_name, f"{run_date:%Y%m%d}", loaded)
    return 0
