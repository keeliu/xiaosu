"""RFC 9457 Problem Details 错误模型与 FastAPI 异常处理。"""
from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .context import get_trace_id

logger = logging.getLogger("xiaosu.errors")
PROBLEM_BASE = "https://xiaosu.local/problems/"


class AppError(Exception):
    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        detail: str | None = None,
        *,
        retryable: bool = False,
        errors: list[dict[str, Any]] | None = None,
        title: str | None = None,
        headers: dict[str, str] | None = None,
    ):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.detail = detail
        self.retryable = retryable
        self.errors = errors or []
        self.title = title or message
        self.headers = headers or {}

    def payload(self, trace_id: str | None = None) -> dict[str, Any]:
        return {
            "type": PROBLEM_BASE + self.code.lower().replace("_", "-"),
            "title": self.title,
            "status": self.status_code,
            "code": self.code,
            "message": self.message,
            "detail": self.detail or self.message,
            "retryable": self.retryable,
            "trace_id": trace_id or get_trace_id(),
            "errors": self.errors,
        }


def not_found(object_name: str, ident: str | None = None) -> AppError:
    detail = f"{object_name} 不存在" + (f"：{ident}" if ident else "")
    return AppError(404, "NOT_FOUND", detail, detail)


def forbidden(message: str = "当前账号无权执行该操作", detail: str | None = None) -> AppError:
    return AppError(403, "FORBIDDEN", message, detail or message)


def bad_request(code: str, message: str, detail: str | None = None, errors: list[dict] | None = None) -> AppError:
    return AppError(400, code, message, detail, errors=errors)


def conflict(code: str, message: str, detail: str | None = None, errors: list[dict] | None = None) -> AppError:
    return AppError(409, code, message, detail, errors=errors)


def validation_error(message: str, detail: str | None = None, errors: list[dict] | None = None) -> AppError:
    return AppError(422, "VALIDATION_ERROR", message, detail, errors=errors)


def service_unavailable(detail: str = "领域服务暂不可用，请稍后重试") -> AppError:
    return AppError(503, "SERVICE_UNAVAILABLE", detail, detail, retryable=True)


def _trace_from_request(request: Request) -> str:
    return getattr(request.state, "trace_id", None) or request.headers.get("X-Trace-Id") or get_trace_id()


def install_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error_handler(request: Request, exc: AppError):
        trace_id = _trace_from_request(request)
        return JSONResponse(
            status_code=exc.status_code,
            content=exc.payload(trace_id),
            headers={"X-Trace-Id": trace_id, **exc.headers},
            media_type="application/problem+json",
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_handler(request: Request, exc: RequestValidationError):
        trace_id = _trace_from_request(request)
        errors = []
        for item in exc.errors():
            loc = ".".join(str(x) for x in item.get("loc", []) if x not in ("body", "query", "path"))
            errors.append({"field": loc or "request", "reason": item.get("msg", "invalid"), "type": item.get("type")})
        payload = AppError(
            422, "VALIDATION_ERROR", "请求参数校验失败", "请求体或查询参数不符合契约",
            errors=errors,
        ).payload(trace_id)
        return JSONResponse(status_code=422, content=payload, headers={"X-Trace-Id": trace_id}, media_type="application/problem+json")

    @app.exception_handler(StarletteHTTPException)
    async def _http_handler(request: Request, exc: StarletteHTTPException):
        trace_id = _trace_from_request(request)
        code = "NOT_FOUND" if exc.status_code == 404 else "HTTP_ERROR"
        detail = exc.detail if isinstance(exc.detail, str) else "请求失败"
        payload = AppError(exc.status_code, code, detail, detail).payload(trace_id)
        return JSONResponse(status_code=exc.status_code, content=payload, headers={"X-Trace-Id": trace_id}, media_type="application/problem+json")

    @app.exception_handler(Exception)
    async def _unhandled_handler(request: Request, exc: Exception):
        trace_id = _trace_from_request(request)
        logger.exception("Unhandled error [trace_id=%s]: %s", trace_id, exc)
        payload = AppError(
            500, "INTERNAL_ERROR", "服务内部错误，请凭 trace_id 联系管理员", "未预期的内部错误",
            retryable=True,
        ).payload(trace_id)
        return JSONResponse(status_code=500, content=payload, headers={"X-Trace-Id": trace_id}, media_type="application/problem+json")
