"""请求级 trace id 上下文。"""
from __future__ import annotations
import uuid
from contextvars import ContextVar

_trace_id: ContextVar[str] = ContextVar("xiaosu_trace_id", default="")


def new_trace_id() -> str:
    return uuid.uuid4().hex


def set_trace_id(value: str | None) -> str:
    tid = (value or "").strip() or new_trace_id()
    _trace_id.set(tid)
    return tid


def get_trace_id() -> str:
    value = _trace_id.get()
    if not value:
        value = new_trace_id()
        _trace_id.set(value)
    return value
