"""The transform stage: `dbt build` (models + tests), then source freshness, logged to ops.pipeline_runs."""

import logging
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

from crawler.config import Settings, now_vn, today_vn
from crawler.models import RunResult

log = logging.getLogger(__name__)
DBT_DIR = Path(__file__).resolve().parent.parent / "dbt"


def _dbt_executable() -> str:
    """The dbt installed next to this Python (the venv or the Docker image), else the one on PATH."""
    candidate = Path(sys.executable).parent / "dbt"
    return str(candidate) if candidate.exists() else (shutil.which("dbt") or "dbt")


def _dbt(*args: str) -> subprocess.CompletedProcess:
    cmd = [_dbt_executable(), *args, "--project-dir", str(DBT_DIR), "--profiles-dir", str(DBT_DIR)]
    log.info("Running: %s", " ".join(cmd))
    proc = subprocess.run(cmd, capture_output=True, text=True)
    print(proc.stdout[-20000:])
    if proc.stderr:
        print(proc.stderr[-5000:])
    return proc


def run(settings: Settings, extra_args: list[str] | None = None, log_run: bool = True) -> int:
    run_id = now_vn().strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:6]
    result = RunResult(run_id=run_id, stage="transform", source="all", run_date=today_vn(),
                       status="SUCCESS", started_at=now_vn())

    build = _dbt("build", *(extra_args or []))
    freshness = _dbt("source", "freshness")
    problems = []
    if build.returncode != 0:
        problems.append("dbt build failed:\n" + build.stdout[-3000:])
    if freshness.returncode != 0:
        problems.append("source freshness failed:\n" + freshness.stdout[-1500:])
    if problems:
        result.status, result.error = "FAILED", "\n".join(problems)[:4000]
    result.finished_at = now_vn()

    if log_run and settings.project_id:
        from crawler.load import BigQueryLoader

        BigQueryLoader(settings.project_id, settings.bq_location).append_runs([result.to_row()])
    log.info("transform: %s in %ss", result.status, result.duration_s)
    return 0 if result.status == "SUCCESS" else 1
