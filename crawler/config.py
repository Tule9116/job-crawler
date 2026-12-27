"""Settings read from environment variables (and a local .env file, if present)."""

import os
from dataclasses import dataclass
from datetime import date, datetime
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


@dataclass(frozen=True)
class Settings:
    project_id: str | None
    bucket: str | None
    bq_location: str
    storage: str            # "gcs" or "local"
    local_dir: str
    delay_seconds: float
    max_pages: int
    user_agent: str

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv()
        bucket = os.getenv("GCS_BUCKET") or None
        return cls(
            project_id=os.getenv("GCP_PROJECT_ID") or None,
            bucket=bucket,
            bq_location=os.getenv("BQ_LOCATION", "US"),
            storage=os.getenv("STORAGE", "gcs" if bucket else "local"),
            local_dir=os.getenv("LOCAL_DATA_DIR", "data"),
            delay_seconds=float(os.getenv("CRAWL_DELAY_SECONDS", "3")),
            max_pages=int(os.getenv("MAX_PAGES_PER_RUN", "300")),
            user_agent=os.getenv(
                "USER_AGENT",
                "job-crawler-study/0.1 (learning project; daily, rate-limited)",
            ),
        )


def now_vn() -> datetime:
    return datetime.now(VN_TZ)


def today_vn() -> date:
    """The crawl date is the calendar day in Vietnam, not UTC."""
    return now_vn().date()
