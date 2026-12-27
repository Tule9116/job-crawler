"""TopDev: job data embedded in the public search page (Next.js flight data).

robots.txt: topdev.vn allows /jobs/search; api.topdev.vn disallows everything,
so the API is not used. 15 jobs per page.

The page streams its data as `self.__next_f.push([1, "<chunk>"])` scripts. Joined
together, the chunks contain `{"jobs":[...],"meta":{"total":..,"last_page":..}}`.
Company details sit in a second copy of the list, referenced by "$<row>:<path>".
This is not a public API, so a front-end release can break it (ParseError).

As of 2026-12-06 TopDev also lists non-IT jobs (sales, retail, HR...): on 2026-12-06 only
93 of 3,794 jobs were IT. `job_categories_ids=1` asks the site for IT jobs only, so a run
takes ~7 pages instead of ~250. dbt still filters by category (var topdev_it_categories)
in case the site ignores the parameter one day.
"""

import json
import re
from collections.abc import Iterator

from crawler.models import JobPosting
from crawler.sources.base import ParseError, RawPage, Source, parse_date, to_number, unique

SEARCH_URL = "https://topdev.vn/jobs/search"
IT_CATEGORY_IDS = "1"   # TopDev's "IT" category; keep in sync with dbt var topdev_it_categories


def page_url(page_no: int) -> str:
    url = f"{SEARCH_URL}?job_categories_ids={IT_CATEGORY_IDS}"
    return url if page_no == 1 else f"{url}&page={page_no}"

_PUSH_RE = re.compile(r'self\.__next_f\.push\(\[1,("(?:[^"\\]|\\.)*")\]\)')
_JOBS_RE = re.compile(r'"jobs":\[')
_decoder = json.JSONDecoder()


def flight_text(html: str) -> str:
    return "".join(json.loads(m.group(1)) for m in _PUSH_RE.finditer(html))


def extract_listing(html: str) -> tuple[list[dict], dict, dict[int, dict]]:
    """Return (jobs, meta, company by job id) from one search page."""
    text = flight_text(html)
    jobs, meta, companies = None, None, {}
    for match in _JOBS_RE.finditer(text):
        try:
            value, end = _decoder.raw_decode(text, match.end() - 1)
        except ValueError:
            continue
        if not isinstance(value, list):
            continue
        for job in value:
            if isinstance(job, dict) and isinstance(job.get("company"), dict) and "id" in job:
                companies[job["id"]] = job["company"]
        if jobs is None and text.startswith(',"meta":', end):
            jobs = value
            meta, _ = _decoder.raw_decode(text, end + len(',"meta":'))
    if jobs is None or not isinstance(meta, dict):
        raise ParseError("TopDev: job list with meta not found in the page")
    return jobs, meta, companies


def to_posting(job: dict, companies: dict[int, dict]) -> JobPosting:
    if "id" not in job or not job.get("title"):
        raise ParseError("TopDev: job without id or title")
    company = job.get("company") if isinstance(job.get("company"), dict) else companies.get(job["id"], {})
    salary = job.get("salary") if isinstance(job.get("salary"), dict) else {}
    addresses = job.get("addresses") if isinstance(job.get("addresses"), dict) else {}

    salary_min = to_number(salary.get("min"))
    salary_max = to_number(salary.get("max"))
    negotiable = (str(salary.get("is_negotiable")) == "1" or not job.get("is_salary_visible")
                  or (salary_min is None and salary_max is None))

    return JobPosting(
        source="topdev",
        source_job_id=str(job["id"]),
        title=job["title"].strip(),
        company_id=str(company.get("id") or job.get("owned_id") or "") or None,
        company_name=(company.get("display_name") or "").strip() or None,
        url=job.get("detail_url") or None,
        cities=unique(addresses.get("address_region_array") or []),
        skills=unique(job.get("skills_arr") or []),
        job_levels=unique(job.get("job_levels_arr") or []),
        experience=job.get("experiences_str") or None,
        contract_type=job.get("contract_types_str") or None,
        category=str(job["job_category_id"]) if job.get("job_category_id") is not None else None,
        salary_min=None if negotiable else salary_min,
        salary_max=None if negotiable else salary_max,
        salary_currency=salary.get("currency") or None,
        is_salary_negotiable=negotiable,
        published_date=parse_date((job.get("published") or {}).get("date"), "%d-%m-%Y"),
        expires_date=parse_date((job.get("expires") or {}).get("date"), "%d-%m-%Y"),
    )


class TopDev(Source):
    name = "topdev"
    min_jobs = 30            # IT jobs only: ~93 on 2026-12-06
    parser_version = "topdev-v1"
    required_fields = ("id", "title", "company", "skills_arr", "job_levels_arr", "job_category_id",
                       "salary", "is_salary_visible", "addresses", "published", "expires",
                       "detail_url", "experiences_str")

    def fetch_pages(self) -> Iterator[RawPage]:
        page_no, last_page = 1, None
        while True:
            url = page_url(page_no)
            body = self.client.get(url).content
            yield RawPage(page_no=page_no, url=url, body=body, ext="html")
            if last_page is None:
                _, meta, _ = extract_listing(body.decode("utf-8"))
                last_page = int(meta.get("last_page") or 1)
            if page_no >= min(last_page, self.max_pages):
                return
            page_no += 1

    def parse(self, page: RawPage) -> list[JobPosting]:
        jobs, _, companies = extract_listing(page.body.decode("utf-8", errors="replace"))
        self.check_contract(page.page_no, jobs)
        return [to_posting(job, companies) for job in jobs]
