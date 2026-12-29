"""对象存储抽象（本地目录实现；生产可替换为 S3/MinIO）。"""
from __future__ import annotations

import hashlib
import mimetypes
import re
import secrets
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .config import get_settings
from .errors import AppError
from .security import safe_filename


@dataclass
class StoredObject:
    uri: str
    path: Path
    sha256: str
    size: int
    mime: str
    filename: str


class LocalStorage:
    def __init__(self, root: Path):
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _resolve(self, uri: str) -> Path:
        if not uri.startswith("local://"):
            raise AppError(400, "INVALID_OBJECT_URI", "对象地址无效")
        rel = uri[len("local://"):]
        candidate = (self.root / rel).resolve()
        try:
            candidate.relative_to(self.root)
        except ValueError as exc:
            raise AppError(400, "INVALID_OBJECT_URI", "对象路径越界") from exc
        return candidate

    def save_bytes(
        self,
        data: bytes,
        category: str = "misc",
        filename: str | None = None,
        mime: str | None = None,
        *,
        key: str | None = None,
    ) -> StoredObject:
        digest = hashlib.sha256(data).hexdigest()
        safe = safe_filename(filename or "file")
        ext = Path(safe).suffix.lower()
        if key:
            rel = f"{category}/{key.lstrip('/')}"
            if not Path(rel).suffix and ext:
                rel += ext
        else:
            rel = f"{category}/{digest[:2]}/{digest[2:4]}/{digest}{ext}"
        # 阻止 key 中的越界片段
        rel = re.sub(r"\.\.+", "_", rel).lstrip("/")
        target = (self.root / rel).resolve()
        try:
            target.relative_to(self.root)
        except ValueError as exc:
            raise AppError(400, "INVALID_OBJECT_URI", "对象路径越界") from exc
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            target.write_bytes(data)
        guessed = mime or mimetypes.guess_type(safe)[0] or "application/octet-stream"
        return StoredObject(uri=f"local://{rel}", path=target, sha256=digest, size=len(data), mime=guessed, filename=safe)

    def save_text(self, text: str, category: str = "misc", filename: str | None = None, **kwargs) -> StoredObject:
        return self.save_bytes(text.encode("utf-8"), category, filename or "file.txt", "text/plain; charset=utf-8", **kwargs)

    def read_bytes(self, uri: str) -> bytes:
        return self._resolve(uri).read_bytes()

    def read_text(self, uri: str) -> str:
        return self.read_bytes(uri).decode("utf-8", errors="replace")

    def exists(self, uri: str) -> bool:
        try:
            return self._resolve(uri).is_file()
        except AppError:
            return False

    def local_path(self, uri: str) -> Path:
        return self._resolve(uri)

    def delete(self, uri: str) -> None:
        try:
            p = self._resolve(uri)
            if p.is_file():
                p.unlink()
        except Exception:
            pass

    def new_temp_name(self, ext: str = "") -> str:
        return secrets.token_hex(8) + (ext if ext.startswith(".") else ("." + ext if ext else ""))


@lru_cache(maxsize=1)
def get_storage() -> LocalStorage:
    settings = get_settings()
    return LocalStorage(settings.data_dir / "objects")


def reset_storage_cache() -> None:
    get_storage.cache_clear()
