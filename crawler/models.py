"""The shared job record every source is parsed into (docs/ARCHITECTURE.md section 4)."""

from dataclasses import asdict, dataclass, field
from datetime import date, datetime


@dataclass
class JobPosting:
    source: str
    source_job_id: str
    title: str
    company_id: str | None = None
    company_name: str | None = None
    url: str | None = None
    cities: list[str] = field(default_factory=list)
    skills: list[str] = field(default_factory=list)
    job_levels: list[str] = field(default_factory=list)
    experience: str | None = None
    contract_type: str | None = None
    category: str | None = None
    salary_min: float | None = None
    salary_max: float | None = None
    salary_currency: str | None = None
    is_salary_negotiable: bool | None = None
    published_date: date | None = None
    expires_date: date | None = None
    recruiter_name: str | None = None     # PII
    recruiter_email: str | None = None    # PII
    # Filled in by the crawl runner, not by the parsers
    parser_version: str | None = None
    run_id: str | None = None
    crawled_date: date | None = None
    crawled_at: datetime | None = None

    def to_row(self) -> dict:
        """A JSON-ready dict for BigQuery / JSONL (dates as ISO strings)."""
        row = asdict(self)
        for key, value in row.items():
            if isinstance(value, (date, datetime)):
                row[key] = value.isoformat()
        return row


@dataclass
class RunResult:
    """One row of ops.pipeline_runs."""
    run_id: str
    stage: str                 # "crawl" or "transform"
    source: str                # a source name, or "all" for transform
    run_date: date
    status: str                # SUCCESS, BLOCKED or FAILED
    started_at: datetime
    finished_at: datetime | None = None
    pages: int = 0
    rows: int = 0
    error: str | None = None

    @property
    def duration_s(self) -> float | None:
        if self.finished_at is None:
            return None
        return round((self.finished_at - self.started_at).total_seconds(), 1)

    def to_row(self) -> dict:
        row = asdict(self)
        row["duration_s"] = self.duration_s
        for key, value in row.items():
            if isinstance(value, (date, datetime)):
                row[key] = value.isoformat()
        return row
