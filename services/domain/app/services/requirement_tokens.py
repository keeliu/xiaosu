"""附件缩略图/内容访问的签名 URL 辅助（依赖 foundation 的 sign_token）。"""
from __future__ import annotations

from ..config import get_settings
from ..security import sign_token

ATTACHMENT_TOKEN_TTL = 7200


def attachment_content_url(attachment_id: str, *, ttl: int | None = None) -> str:
    settings = get_settings()
    token = sign_token(
        {"attachment_id": attachment_id, "scope": "attachment"},
        settings.secret_key,
        ttl if ttl is not None else ATTACHMENT_TOKEN_TTL,
    )
    return f"/api/v1/attachments/{attachment_id}/content?token={token}"
