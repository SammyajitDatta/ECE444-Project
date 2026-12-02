import os
import re
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Protocol

from flask import current_app

_INVALID_WINDOWS_CHARS = re.compile(r'[<>:"\\|?*\x00-\x1f]')
_WINDOWS_DEVICE_NAME = re.compile(
    r"CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[1-9¹²³]"
)


class StorageRepository(Protocol):
    def save(self, key: str, content: bytes) -> str: ...
    def read(self, key: str) -> bytes: ...
    def exists(self, key: str) -> bool: ...
    def delete(self, key: str) -> None: ...


def validate_storage_key(key):
    for part in key.split("/"):
        device = part.partition(".")[0].rstrip(" ").upper()
        if (
            not part
            or part.endswith((".", " "))
            or _INVALID_WINDOWS_CHARS.search(part)
            or _WINDOWS_DEVICE_NAME.fullmatch(device)
        ):
            raise ValueError(
                "Storage keys must use Windows-safe relative paths with '/' separators"
            )


class LocalStorageRepository:
    def __init__(self, root):
        self._root = root.resolve()

    def _path(self, key):
        validate_storage_key(key)
        path = (self._root / key).resolve()
        if path == self._root or not path.is_relative_to(self._root):
            raise ValueError("Storage key resolves outside DATA_PATH")
        return path

    def save(self, key, content):
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        staged = None
        try:
            with NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
                staged = Path(temporary.name)
                temporary.write(content)
            staged.replace(path)
        finally:
            if staged is not None:
                staged.unlink(missing_ok=True)
        return key

    def read(self, key):
        path = self._path(key)
        if not path.is_file():
            raise FileNotFoundError(key)
        return path.read_bytes()

    def exists(self, key):
        return self._path(key).is_file()

    def delete(self, key):
        path = self._path(key)
        if path.is_file():
            path.unlink(missing_ok=True)


def create_storage_repository(backend_dir):
    mode = os.getenv("MODE", "local").strip().lower()
    if mode == "local":
        directory = Path(os.getenv("DATA_PATH", "").strip() or "data").expanduser()
        return LocalStorageRepository(backend_dir / directory)
    if mode == "hosted":
        from app.repos.s3_storage_repository import S3StorageRepository

        url = os.getenv("STORAGE_BUCKET_URL", "").strip()
        if not re.fullmatch(r"s3://[a-z0-9][a-z0-9.-]*/?", url):
            raise ValueError(
                "MODE=hosted requires STORAGE_BUCKET_URL=s3://your-bucket-name"
            )
        return S3StorageRepository(
            url.removeprefix("s3://").rstrip("/"),
            os.getenv("STORAGE_ENDPOINT_URL", "").strip() or None,
        )
    raise ValueError("MODE must be 'local' or 'hosted'")


def get_storage_repository():
    return current_app.extensions["storage_repository"]
