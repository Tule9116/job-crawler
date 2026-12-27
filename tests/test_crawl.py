"""crawl_source: statuses, bronze written before parsing, dedupe, minimum-jobs guard."""

import gzip
from datetime import date

from crawler.crawl import crawl_source
from crawler.http import BlockedError
from crawler.models import JobPosting
from crawler.sources.base import ParseError, RawPage, Source
from crawler.storage import LocalStorage


class FakeSource(Source):
    name = "fake"
    min_jobs = 2
    parser_version = "fake-v1"

    def __init__(self, pages, error_on_parse=None, error_on_fetch=None, bad_pages=()):
        super().__init__(client=None, max_pages=10)
        self.pages = pages
        self.error_on_parse = error_on_parse     # every page fails to parse
        self.error_on_fetch = error_on_fetch     # raised after the last page
        self.bad_pages = set(bad_pages)          # these page numbers fail to parse
        self.fetched = 0

    def fetch_pages(self):
        for n, ids in enumerate(self.pages, start=1):
            self.fetched += 1
            yield RawPage(n, f"https://fake/{n}", ",".join(ids).encode(), "json")
        if self.error_on_fetch:
            raise self.error_on_fetch

    def parse(self, page):
        if self.error_on_parse:
            raise self.error_on_parse
        if page.page_no in self.bad_pages:
            raise ParseError("new layout")
        return [JobPosting(source="fake", source_job_id=i, title=f"Job {i}")
                for i in page.body.decode().split(",")]


def run(source, tmp_path, **kwargs):
    storage = LocalStorage(str(tmp_path))
    return crawl_source(source, storage, "run1", date(2026, 12, 5), **kwargs), storage


def test_success_dedupes_and_stamps_run_fields(tmp_path):
    (result, jobs), storage = run(FakeSource([["1", "2"], ["2", "3"]]), tmp_path)
    assert result.status == "SUCCESS" and result.pages == 2 and result.rows == 3
    assert sorted(j.source_job_id for j in jobs) == ["1", "2", "3"]
    assert all(j.run_id == "run1" and j.crawled_date == date(2026, 12, 5) for j in jobs)
    assert all(j.parser_version == "fake-v1" for j in jobs)
    files = storage.list("bronze/source=fake/dt=2026-12-05/run=run1/")
    assert len(files) == 2
    assert gzip.decompress(storage.get(files[0])) == b"1,2"


def test_parse_error_fails_but_keeps_bronze(tmp_path):
    (result, jobs), storage = run(FakeSource([["1", "2"]], error_on_parse=ParseError("layout")), tmp_path)
    assert result.status == "FAILED" and "layout" in result.error
    assert jobs == []
    assert len(storage.list("bronze/")) == 1      # raw page saved, can be reparsed after the fix


def test_blocked_source(tmp_path):
    (result, jobs), _ = run(FakeSource([["1", "2"]], error_on_fetch=BlockedError("403")), tmp_path)
    assert result.status == "BLOCKED" and jobs == []


def test_too_few_jobs_fails(tmp_path):
    (result, _), _ = run(FakeSource([["1"]]), tmp_path)
    assert result.status == "FAILED" and "only 1 jobs" in result.error


def test_test_runs_skip_the_minimum(tmp_path):
    (result, _), _ = run(FakeSource([["1"]]), tmp_path, enforce_min_jobs=False)
    assert result.status == "SUCCESS"


# ─── layout change in the middle of a run (schema drift) ─────────────────────

def test_layout_change_mid_run_keeps_fetching_so_bronze_is_complete(tmp_path):
    pages = [[str(i)] for i in range(1, 7)]                  # 6 pages, the site changes from page 4
    source = FakeSource(pages, bad_pages={4, 5, 6})
    (result, jobs), storage = run(source, tmp_path)
    assert result.status == "FAILED" and jobs == []          # nothing half-loaded into raw
    assert "3 of 6 pages failed" in result.error and "page 4" in result.error
    assert source.fetched == 6                                # every page fetched...
    assert len(storage.list("bronze/")) == 6                  # ...and saved, so reparse can rebuild the day


def test_nothing_parses_from_the_start_stops_early(tmp_path):
    pages = [[str(i)] for i in range(1, 11)]
    source = FakeSource(pages, bad_pages=set(range(1, 11)))   # e.g. an unrecognised block page
    (result, _), storage = run(source, tmp_path)
    assert result.status == "FAILED" and "stopped early" in result.error
    assert source.fetched == 3                                # no hundreds of useless requests
    assert len(storage.list("bronze/")) == 3


def test_blocked_mid_run_stops_at_once(tmp_path):
    source = FakeSource([["1"], ["2"]], error_on_fetch=BlockedError("403"))
    (result, _), _ = run(source, tmp_path)
    assert result.status == "BLOCKED" and source.fetched == 2
