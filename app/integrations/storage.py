import os
from pathlib import Path
from typing import Protocol

from app.core.config import get_settings


class Storage(Protocol):
    async def put(self, data: bytes, key: str) -> str: ...
    def signed_url(self, key: str) -> str: ...
    def url(self, key: str) -> str: ...


def strip_exif(data: bytes) -> tuple[bytes, bool]:
    """Remove JPEG APP1/Exif segments. Returns (cleaned_bytes, was_stripped)."""
    if len(data) < 4 or data[0:2] != b"\xff\xd8":
        return data, False
    out = bytearray(data[0:2])
    pos = 2
    stripped = False
    n = len(data)
    while pos + 4 <= n:
        if data[pos] != 0xFF:
            out.extend(data[pos:])
            return bytes(out), stripped
        marker = data[pos + 1]
        if marker == 0xDA:
            out.extend(data[pos:])
            return bytes(out), stripped
        if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
            out.extend(data[pos : pos + 2])
            pos += 2
            continue
        seg_len = int.from_bytes(data[pos + 2 : pos + 4], "big")
        end = pos + 2 + seg_len
        if end > n:
            out.extend(data[pos:])
            return bytes(out), stripped
        segment = data[pos:end]
        if marker == 0xE1 and b"Exif\x00" in segment[:16]:
            stripped = True
        else:
            out.extend(segment)
        pos = end
    out.extend(data[pos:])
    return bytes(out), stripped


class LocalStorage:
    def __init__(self, base_dir: str | None = None) -> None:
        self.base_dir = Path(base_dir or get_settings().STORAGE_LOCAL_DIR)

    def _path(self, key: str) -> Path:
        safe = key.replace("\\", "/").lstrip("/")
        if ".." in safe.split("/"):
            raise ValueError("invalid storage key")
        return self.base_dir / safe

    async def put(self, data: bytes, key: str) -> str:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return self.url(key)

    def url(self, key: str) -> str:
        return f"/storage/{key.lstrip('/')}"

    def signed_url(self, key: str) -> str:
        return self.url(key)

    def read(self, key: str) -> bytes:
        return self._path(key).read_bytes()


_storage: Storage | None = None


def get_storage() -> Storage:
    global _storage
    if _storage is None:
        _storage = LocalStorage()
    return _storage


def reset_storage() -> None:
    global _storage
    _storage = None
