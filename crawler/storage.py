"""The data lake: append-only object storage (GCS in the cloud, a folder locally).

Writes are create-only. The crawler's service account may create objects but not
overwrite or delete them, so every run writes under its own run=<run_id> folder.
"""

from pathlib import Path
from typing import Protocol


class Storage(Protocol):
    def put(self, path: str, data: bytes, content_type: str) -> str: ...
    def get(self, path: str) -> bytes: ...
    def list(self, prefix: str) -> list[str]: ...


class LocalStorage:
    def __init__(self, base_dir: str):
        self.base = Path(base_dir)

    def put(self, path: str, data: bytes, content_type: str) -> str:
        target = self.base / path
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as fh:            # "x": fail if it exists, like GCS create-only
            fh.write(data)
        return str(target)

    def get(self, path: str) -> bytes:
        return (self.base / path).read_bytes()

    def list(self, prefix: str) -> list[str]:
        root = self.base / prefix
        if not root.exists():
            return []
        return sorted(str(p.relative_to(self.base)) for p in root.rglob("*") if p.is_file())


class GcsStorage:
    def __init__(self, bucket: str, project_id: str | None = None):
        from google.cloud import storage  # imported here so local runs need no GCP setup

        self.client = storage.Client(project=project_id)
        self.bucket = self.client.bucket(bucket)

    def put(self, path: str, data: bytes, content_type: str) -> str:
        blob = self.bucket.blob(path)
        blob.upload_from_string(data, content_type=content_type, if_generation_match=0)
        return f"gs://{self.bucket.name}/{path}"

    def get(self, path: str) -> bytes:
        return self.bucket.blob(path).download_as_bytes()

    def list(self, prefix: str) -> list[str]:
        return sorted(blob.name for blob in self.client.list_blobs(self.bucket, prefix=prefix))


def make_storage(settings) -> Storage:
    if settings.storage == "gcs":
        if not settings.bucket:
            raise ValueError("STORAGE=gcs needs GCS_BUCKET")
        return GcsStorage(settings.bucket, settings.project_id)
    return LocalStorage(settings.local_dir)


def bronze_prefix(source: str, crawled_date, run_id: str) -> str:
    return f"bronze/source={source}/dt={crawled_date.isoformat()}/run={run_id}/"
