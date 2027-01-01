"""Private evidence storage. Files are only served through an authorized API call."""

from pathlib import Path
from typing import Any, Protocol

from app.config import Settings


class Storage(Protocol):
    def put(self, key: str, data: bytes) -> None: ...
    def get(self, key: str) -> bytes: ...
    def delete(self, key: str) -> None: ...


class LocalStorage:
    """For development. Deployment needs a Cloud Storage implementation."""

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    def _path(self, key: str) -> Path:
        path = (self.root / key).resolve()
        if not path.is_relative_to(self.root):
            raise ValueError("storage key escapes the storage folder")
        return path

    def put(self, key: str, data: bytes) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as file:  # never overwrites original evidence
            file.write(data)

    def get(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)


class GcsStorage:
    """Google Cloud Storage. The bucket must be private."""

    def __init__(self, bucket: str, client: Any = None) -> None:
        if client is None:
            from google.cloud import storage  # only needed in deployment

            client = storage.Client()
        self._bucket = client.bucket(bucket)

    def put(self, key: str, data: bytes) -> None:
        # Generation 0 means "only if it does not exist": evidence is never overwritten.
        self._bucket.blob(key).upload_from_string(
            data, content_type="application/octet-stream", if_generation_match=0
        )

    def get(self, key: str) -> bytes:
        return bytes(self._bucket.blob(key).download_as_bytes())

    def delete(self, key: str) -> None:
        self._bucket.blob(key).delete()


def build_storage(settings: Settings) -> Storage:
    if settings.storage_backend == "gcs":
        if not settings.gcs_bucket:
            raise ValueError("Set RELIEFOPS_GCS_BUCKET to use Cloud Storage.")
        return GcsStorage(settings.gcs_bucket)
    return LocalStorage(settings.storage_dir)
