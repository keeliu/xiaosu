"""HTTP 中间件：trace id 与 JSON 写请求的 Idempotency-Key 支持。"""
from __future__ import annotations

import hashlib
import json
from typing import Any

from fastapi.responses import JSONResponse, Response
from sqlalchemy.exc import IntegrityError
from starlette.middleware.base import BaseHTTPMiddleware

from .config import get_settings
from .context import get_trace_id, set_trace_id
from .db import get_session_factory
from .errors import AppError
from .models import IdempotencyKey

WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


class TraceIdMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        incoming = request.headers.get("X-Trace-Id")
        trace_id = set_trace_id(incoming)
        request.state.trace_id = trace_id
        response = await call_next(request)
        response.headers["X-Trace-Id"] = trace_id
        return response


def _actor_and_tenant(request) -> tuple[str, str]:
    settings = get_settings()
    actor = (request.headers.get("X-Xiaosu-User") or "").strip()
    if settings.demo_auth:
        actor = actor or "user-admin"
        tenant = "tenant_demo"
    else:
        tenant = (request.headers.get("X-Xiaosu-User-Tenant") or "tenant_demo").strip() or "tenant_demo"
    return actor, tenant


class IdempotencyMiddleware(BaseHTTPMiddleware):
    """仅对带 Idempotency-Key 的 JSON 写请求生效；不缓存 multipart/文件/SSE。"""

    async def dispatch(self, request, call_next):
        key = (request.headers.get("Idempotency-Key") or "").strip()
        content_type = (request.headers.get("content-type") or "").lower()
        if (
            not key
            or request.method not in WRITE_METHODS
            or "application/json" not in content_type
            or not request.url.path.startswith("/api/v1/")
            or request.url.path.startswith("/api/v1/imports/precheck")
        ):
            return await call_next(request)

        body = await request.body()
        request_hash = hashlib.sha256(request.method.encode() + b"\n" + request.url.path.encode() + b"\n" + body).hexdigest()
        actor_id, tenant_id = _actor_and_tenant(request)
        method = request.method
        path = request.url.path
        session = get_session_factory()()
        try:
            existing = session.query(IdempotencyKey).filter_by(
                tenant_id=tenant_id, key=key, method=method, path=path
            ).first()
            if existing is not None:
                if existing.actor_id and actor_id and existing.actor_id != actor_id:
                    return self._problem(409, "IDEMPOTENCY_KEY_REUSED", "该幂等键已由其他用户使用", request)
                if existing.request_hash != request_hash:
                    return self._problem(409, "IDEMPOTENCY_KEY_REUSED", "同一幂等键携带了不同的请求内容", request)
                return JSONResponse(
                    status_code=existing.status_code,
                    content=existing.response_json,
                    headers={"X-Idempotent-Replay": "true", "X-Trace-Id": get_trace_id()},
                )
        finally:
            session.close()

        response = await call_next(request)
        # 仅缓存 JSON 响应且非 5xx；流式/HTML/文件响应不缓存。
        resp_ct = (response.headers.get("content-type") or "").lower()
        if "application/json" not in resp_ct:
            return response
        chunks: list[bytes] = []
        async for chunk in response.body_iterator:
            chunks.append(chunk if isinstance(chunk, bytes) else str(chunk).encode())
        raw = b"".join(chunks)
        new_headers = {k: v for k, v in response.headers.items() if k.lower() not in {"content-length", "content-encoding"}}
        if response.status_code < 500:
            try:
                parsed: Any = json.loads(raw.decode("utf-8")) if raw else None
                session = get_session_factory()()
                try:
                    row = IdempotencyKey(
                        tenant_id=tenant_id,
                        key=key,
                        actor_id=actor_id or None,
                        method=method,
                        path=path,
                        request_hash=request_hash,
                        status_code=response.status_code,
                        response_json=parsed,
                    )
                    session.add(row)
                    session.commit()
                except IntegrityError:
                    session.rollback()
                finally:
                    session.close()
            except Exception:
                pass
        return Response(content=raw, status_code=response.status_code, headers=new_headers, media_type=response.media_type)

    def _problem(self, status: int, code: str, message: str, request) -> JSONResponse:
        trace_id = get_trace_id()
        body = AppError(status, code, message, message).payload(trace_id)
        return JSONResponse(status_code=status, content=body, media_type="application/problem+json", headers={"X-Trace-Id": trace_id})
