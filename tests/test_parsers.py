"""Parsers on trimmed real responses (tests/fixtures). Contact details in fixtures are fake."""

import json
from datetime import date
from pathlib import Path

import pytest

from crawler.sources.base import ParseError, RawPage
from crawler.sources.topdev import TopDev, page_url
from crawler.sources.vietnamworks import VietnamWorks

FIXTURES = Path(__file__).parent / "fixtures"


def page(name: str, ext: str) -> RawPage:
    return RawPage(1, name, (FIXTURES / name).read_bytes(), ext)


# ─── TopDev ──────────────────────────────────────────────────────────────────

def test_topdev_parses_jobs_split_across_chunks():
    jobs = TopDev(None, 1).parse(page("topdev_search.html", "html"))
    assert [j.source_job_id for j in jobs] == ["2148825", "2145462"]
    first = jobs[0]
    assert first.source == "topdev"
    assert first.company_name == "CÔNG TY CỔ PHẦN TIN HỌC MI MI"     # resolved from the "$33:..." reference
    assert first.cities == ["Thành phố Hồ Chí Minh"]
    assert first.published_date == date(2026, 11, 27)
    assert first.expires_date == date(2026, 12, 27)


def test_topdev_salary_negotiable_vs_visible():
    negotiable, visible = TopDev(None, 1).parse(page("topdev_search.html", "html"))
    assert negotiable.is_salary_negotiable is True
    assert negotiable.salary_min is None and negotiable.salary_max is None
    assert visible.is_salary_negotiable is False
    assert (visible.salary_min, visible.salary_max, visible.salary_currency) == (20_000_000, 35_000_000, "VND")


def test_topdev_layout_change_raises_parse_error():
    with pytest.raises(ParseError):
        TopDev(None, 1).parse(RawPage(1, "x", b"<html><body>new layout</body></html>", "html"))


# ─── VietnamWorks ────────────────────────────────────────────────────────────

def test_vietnamworks_contact_kept_only_when_shown():
    shown, hidden, _ = VietnamWorks(None, 1).parse(page("vietnamworks_search.json", "json"))
    assert (shown.recruiter_name, shown.recruiter_email) == ("Nguyen Van A", "hr.a@example.com")
    assert (hidden.recruiter_name, hidden.recruiter_email) == (None, None)


def test_vietnamworks_salary_and_dates():
    negotiable, _, visible = VietnamWorks(None, 1).parse(page("vietnamworks_search.json", "json"))
    assert negotiable.is_salary_negotiable is True and negotiable.salary_min is None
    assert visible.is_salary_negotiable is False
    assert visible.salary_min == 1000 and visible.salary_currency == "USD"
    assert isinstance(visible.expires_date, date)
    assert visible.url.startswith("https://www.vietnamworks.com/")


def test_vietnamworks_unexpected_payload_raises_parse_error():
    with pytest.raises(ParseError):
        VietnamWorks(None, 1).parse(RawPage(1, "x", b'{"error": "changed"}', "json"))


# ─── data contract: a renamed key must fail loudly, not become empty values ──

def test_topdev_renamed_key_breaks_the_contract():
    body = (FIXTURES / "topdev_search.html").read_bytes().replace(b"skills_arr", b"skills_list")
    with pytest.raises(ParseError, match="skills_arr"):
        TopDev(None, 1).parse(RawPage(1, "x", body, "html"))


def test_vietnamworks_renamed_key_breaks_the_contract():
    payload = json.loads((FIXTURES / "vietnamworks_search.json").read_bytes())
    for job in payload["data"]:
        job["expiryDate"] = job.pop("expiredOn")
    with pytest.raises(ParseError, match="expiredOn"):
        VietnamWorks(None, 1).parse(RawPage(1, "x", json.dumps(payload).encode(), "json"))


def test_one_odd_record_does_not_break_the_contract():
    source = VietnamWorks(None, 1)
    records = [{k: 1 for k in source.required_fields} for _ in range(10)]
    del records[0]["skills"]                                   # 90% still have it
    source.check_contract(1, records)                          # no error


def test_topdev_asks_for_it_jobs_only_on_every_page():
    assert page_url(1) == "https://topdev.vn/jobs/search?job_categories_ids=1"
    assert page_url(2) == "https://topdev.vn/jobs/search?job_categories_ids=1&page=2"
