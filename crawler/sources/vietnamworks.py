"""VietnamWorks: the site's own JSON search API, filtered to the IT job function.

robots.txt: www.vietnamworks.com allows job pages; ms.vietnamworks.com has no
robots.txt (404). 50 jobs per request, about 12 requests a day.
"""

import json
from collections.abc import Iterator
from datetime import datetime

from crawler.config import VN_TZ
from crawler.models import JobPosting
from crawler.sources.base import ParseError, RawPage, Source, to_number, unique

SEARCH_URL = "https://ms.vietnamworks.com/job-search/v1.0/search"
IT_JOB_FUNCTION = 5          # "Information Technology/Telecommunications"
PAGE_SIZE = 50


def search_body(page: int) -> dict:
    return {
        "userId": 0,
        "query": "",
        "filter": [{"field": "jobFunction",
                    "value": json.dumps([{"parentId": IT_JOB_FUNCTION, "childrenIds": [-1]}])}],
        "ranges": [],
        "order": [],
        "hitsPerPage": PAGE_SIZE,
        "page": page,
        "retrieveFields": [],          # empty = every field; the full response goes to bronze
        "summaryVersion": "",
    }


def _iso_date(value: str | None):
    if not value:
        return None
    try:
        return datetime.fromisoformat(value).astimezone(VN_TZ).date()
    except ValueError:
        return None


def to_posting(job: dict) -> JobPosting:
    job_id = job.get("jobId")
    if job_id is None or not job.get("jobTitle"):
        raise ParseError("VietnamWorks: job without jobId or jobTitle")

    url = job.get("jobUrl")
    if not url and job.get("alias"):
        url = f"https://www.vietnamworks.com/{job['alias']}-{job_id}-jv"

    function = job.get("jobFunction") or {}
    children = function.get("children") or []

    salary_min = to_number(job.get("salaryMin"))
    salary_max = to_number(job.get("salaryMax"))
    negotiable = not job.get("isSalaryVisible") or (salary_min is None and salary_max is None)

    # Contact details only when the employer chose to show them on the site
    show_contact = bool(job.get("isShowContact"))

    return JobPosting(
        source="vietnamworks",
        source_job_id=str(job_id),
        title=job["jobTitle"].strip(),
        company_id=str(job["companyId"]) if job.get("companyId") is not None else None,
        company_name=(job.get("companyName") or "").strip() or None,
        url=url,
        cities=unique(loc.get("cityNameVI") for loc in job.get("workingLocations") or []),
        skills=unique(s.get("skillName") for s in job.get("skills") or []),
        job_levels=unique([job.get("jobLevelVI")]),
        experience=str(job["yearsOfExperience"]) if job.get("yearsOfExperience") else None,
        contract_type=None,
        category=children[0].get("name") if children else function.get("parentName"),
        salary_min=None if negotiable else salary_min,
        salary_max=None if negotiable else salary_max,
        salary_currency=job.get("salaryCurrency"),
        is_salary_negotiable=negotiable,
        published_date=_iso_date(job.get("approvedOn") or job.get("onlineOn")),
        expires_date=_iso_date(job.get("expiredOn")),
        recruiter_name=(job.get("contactName") or None) if show_contact else None,
        recruiter_email=(job.get("emailAddress") or None) if show_contact else None,
    )


class VietnamWorks(Source):
    name = "vietnamworks"
    min_jobs = 50
    parser_version = "vietnamworks-v1"
    required_fields = ("jobId", "jobTitle", "companyName", "skills", "jobLevelVI", "workingLocations",
                       "salaryMin", "salaryMax", "salaryCurrency", "isSalaryVisible", "approvedOn",
                       "expiredOn", "jobFunction", "isShowContact", "yearsOfExperience")

    def fetch_pages(self) -> Iterator[RawPage]:
        page, total_pages = 0, None
        while True:
            resp = self.client.post_json(SEARCH_URL, search_body(page))
            yield RawPage(page_no=page + 1, url=f"{SEARCH_URL}#page={page}", body=resp.content, ext="json")
            if total_pages is None:
                total_pages = int(resp.json().get("meta", {}).get("nbPages") or 1)
            page += 1
            if page >= min(total_pages, self.max_pages):
                return

    def parse(self, page: RawPage) -> list[JobPosting]:
        try:
            payload = json.loads(page.body)
        except ValueError as exc:
            raise ParseError(f"VietnamWorks page {page.page_no}: not JSON") from exc
        jobs = payload.get("data")
        if not isinstance(jobs, list):
            raise ParseError(f"VietnamWorks page {page.page_no}: no 'data' list")
        self.check_contract(page.page_no, jobs)
        return [to_posting(job) for job in jobs]
