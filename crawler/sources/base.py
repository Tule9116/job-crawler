"""What every source adapter implements (docs/ARCHITECTURE.md section 3)."""

from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime

from crawler.http import PoliteClient
from crawler.models import JobPosting


class ParseError(Exception):
    """The response no longer has the shape the parser expects (schema drift)."""


@dataclass
class RawPage:
    page_no: int
    url: str
    body: bytes
    ext: str            # "html" or "json"


class Source(ABC):
    name: str
    min_jobs: int = 10   # fewer jobs than this in a full run is treated as a failure
    # Bump when the parser changes what it reads; stored on every row (raw.*.parser_version),
    # so you can always tell which code produced a row.
    parser_version: str = "v1"
    # Data contract: keys every raw job record must have. A renamed key would otherwise turn
    # into silent NULLs / empty lists ("silent schema drift"); this makes it a loud ParseError.
    required_fields: tuple[str, ...] = ()
    # Share of a page's jobs that must have each key. Below 1.0 so one odd record does not fail a day.
    contract_min_share: float = 0.9

    def __init__(self, client: PoliteClient, max_pages: int):
        self.client = client
        self.max_pages = max_pages

    def check_contract(self, page_no: int, records: list[dict]) -> None:
        """Raise ParseError if a required key is missing from too many records of this page."""
        if not records:
            return
        missing = []
        for key in self.required_fields:
            share = sum(1 for r in records if isinstance(r, dict) and key in r) / len(records)
            if share < self.contract_min_share:
                missing.append(f"{key} ({share:.0%})")
        if missing:
            raise ParseError(f"{self.name} page {page_no}: contract broken, missing keys: "
                             + ", ".join(missing))

    @abstractmethod
    def fetch_pages(self) -> Iterator[RawPage]:
        """Yield every listing page of today's run, as fetched."""

    @abstractmethod
    def parse(self, page: RawPage) -> list[JobPosting]:
        """Turn one raw page into job records. Raise ParseError if the shape changed."""


def parse_date(value: str | None, fmt: str) -> date | None:
    if not value:
        return None
    try:
        return datetime.strptime(value, fmt).date()
    except ValueError:
        return None


def to_number(value) -> float | None:
    """0, "0", "" and None all mean "no figure"."""
    if value in (None, "", "0", 0):
        return None
    try:
        number = float(str(value).replace(",", ""))
    except ValueError:
        return None
    return number if number > 0 else None


def unique(items) -> list[str]:
    seen: list[str] = []
    for item in items:
        item = (item or "").strip()
        if item and item not in seen:
            seen.append(item)
    return seen
