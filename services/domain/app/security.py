"""安全与隐私工具：USCC 校验、脱敏、令牌、密钥加密、哈希。"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
import time
from datetime import date, datetime, timezone
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

USCC_CHARSET = "0123456789ABCDEFGHJKLMNPQRTUWXY"
USCC_WEIGHTS = [1, 3, 9, 27, 19, 26, 16, 17, 20, 29, 25, 13, 8, 24, 10, 30, 28]
PHONE_RE = re.compile(r"^[+0-9][0-9\-\s()]{5,24}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class TokenError(Exception):
    pass


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def normalize_uscc(value: str | None) -> str:
    return re.sub(r"\s+", "", (value or "")).upper()


def uscc_check_char(first17: str) -> str | None:
    if len(first17) != 17 or any(ch not in USCC_CHARSET for ch in first17):
        return None
    total = sum(USCC_CHARSET.index(ch) * w for ch, w in zip(first17, USCC_WEIGHTS))
    check_index = (31 - total % 31) % 31
    return USCC_CHARSET[check_index]


def make_uscc(first17: str) -> str:
    check = uscc_check_char(first17)
    if check is None:
        raise ValueError("invalid USCC prefix")
    return first17 + check


def random_uscc(prefix: str = "91330200MA2") -> str:
    prefix = normalize_uscc(prefix)
    if len(prefix) > 17 or any(ch not in USCC_CHARSET for ch in prefix):
        raise ValueError("invalid USCC prefix")
    body = prefix + "".join(secrets.choice(USCC_CHARSET) for _ in range(17 - len(prefix)))
    return make_uscc(body)


def validate_uscc(value: str | None) -> bool:
    code = normalize_uscc(value)
    if len(code) != 18 or any(ch not in USCC_CHARSET for ch in code):
        return False
    check = uscc_check_char(code[:17])
    return bool(check and check == code[17])


def validate_phone(value: str | None) -> bool:
    if not value:
        return False
    v = value.strip()
    if len(re.sub(r"\D", "", v)) < 6:
        return False
    return bool(PHONE_RE.match(v))


def validate_email(value: str | None) -> bool:
    return bool(value and EMAIL_RE.match(value.strip()))


def mask_phone(value: str | None) -> str:
    raw = (value or "").strip()
    digits = re.sub(r"\D", "", raw)
    if not digits:
        return ""
    if len(digits) <= 4:
        return "•" * len(digits)
    if len(digits) <= 8:
        return digits[:2] + "•" * (len(digits) - 4) + digits[-2:]
    return digits[:3] + "•" * (len(digits) - 7) + digits[-4:]


def mask_email(value: str | None) -> str:
    raw = (value or "").strip()
    if not raw or "@" not in raw:
        return ""
    local, domain = raw.split("@", 1)
    if len(local) <= 1:
        return "*@" + domain
    if len(local) == 2:
        return local[0] + "*@" + domain
    return local[:2] + "…@" + domain


def mask_uscc(value: str | None) -> str:
    raw = normalize_uscc(value)
    if len(raw) < 10:
        return "•" * len(raw)
    return raw[:6] + "••••••" + raw[-2:]


def mask_secret(value: str | None) -> str:
    raw = value or ""
    if not raw:
        return ""
    if len(raw) <= 4:
        return "••••••••"
    return "••••••••" + raw[-4:]


def mask_name(value: str | None) -> str:
    raw = (value or "").strip()
    if len(raw) <= 1:
        return raw
    if len(raw) == 2:
        return raw[0] + "*"
    return raw[0] + "*" * (len(raw) - 2) + raw[-1]


def new_access_key() -> str:
    return secrets.token_urlsafe(24)


def _b64e(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64d(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + padding)


def sign_token(payload: dict[str, Any], secret: str, ttl_seconds: int | None = None) -> str:
    body = dict(payload)
    if ttl_seconds is not None:
        body["exp"] = int(time.time()) + int(ttl_seconds)
    raw = _b64e(json.dumps(body, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    sig = hmac.new(secret.encode("utf-8"), raw.encode("ascii"), hashlib.sha256).digest()
    return raw + "." + _b64e(sig)


def verify_token(token: str, secret: str, *, verify_exp: bool = True) -> dict[str, Any]:
    try:
        raw, sig_text = token.split(".", 1)
        expected = hmac.new(secret.encode("utf-8"), raw.encode("ascii"), hashlib.sha256).digest()
        provided = _b64d(sig_text)
        if not hmac.compare_digest(expected, provided):
            raise TokenError("签名校验失败")
        payload = json.loads(_b64d(raw).decode("utf-8"))
        if verify_exp and "exp" in payload and int(payload["exp"]) < int(time.time()):
            raise TokenError("令牌已过期")
        return payload
    except TokenError:
        raise
    except Exception as exc:
        raise TokenError("令牌无效") from exc


def _fernet(secret: str) -> Fernet:
    key = base64.urlsafe_b64encode(hashlib.sha256(secret.encode("utf-8")).digest())
    return Fernet(key)


def encrypt_secret(plaintext: str, secret: str) -> str:
    return _fernet(secret).encrypt(plaintext.encode("utf-8")).decode("ascii")


def decrypt_secret(ciphertext: str | None, secret: str) -> str | None:
    if not ciphertext:
        return None
    try:
        return _fernet(secret).decrypt(ciphertext.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError, Exception):
        return None


def today_utc() -> date:
    return datetime.now(timezone.utc).date()


def parse_date(value: str | date | datetime | None) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def safe_filename(name: str, max_len: int = 120) -> str:
    base = (name or "file").replace("\\", "/").split("/")[-1]
    base = re.sub(r"[\x00-\x1f<>:\"|?*]", "_", base).strip(" .")
    if not base:
        base = "file"
    if len(base) > max_len:
        stem, dot, ext = base.rpartition(".")
        if dot and len(ext) <= 12:
            base = stem[: max_len - len(ext) - 1] + "." + ext
        else:
            base = base[:max_len]
    return base
