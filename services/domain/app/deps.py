"""通用依赖与分页辅助。"""
from __future__ import annotations

from fastapi import Query

from .auth import UserContext, get_current_user, require_admin, require_permission
from .db import get_db

__all__ = ["get_db", "get_current_user", "require_admin", "require_permission", "UserContext", "pagination"]


def pagination(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100)) -> tuple[int, int]:
    return page, page_size
