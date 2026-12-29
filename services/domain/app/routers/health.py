"""健康检查：不要求认证，不泄露密钥/内部配置。"""
from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import text

from ..config import get_settings
from ..db import get_engine
from ..storage import get_storage

router = APIRouter(tags=["health"])
VERSION = "0.1.0"


def _db_status() -> tuple[bool, str]:
    try:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
        return True, "ok"
    except Exception as exc:
        return False, f"数据库不可用：{type(exc).__name__}"


def _storage_status() -> tuple[bool, str]:
    try:
        root = get_storage().root
        return root.exists(), "ok" if root.exists() else "存储目录不可用"
    except Exception as exc:
        return False, f"对象存储不可用：{type(exc).__name__}"


def _weknora_status() -> dict:
    settings = get_settings()
    configured = bool(settings.weknora_base_url or settings.weknora_mock)
    return {
        "configured": configured,
        "status": "configured" if configured else "not_configured",
        "note": "未配置 WeKnora；默认使用本地已发布证据并显式标注降级" if not configured else "已配置，详细连通性由连接测试确认",
    }


@router.get("/healthz")
def healthz() -> dict:
    settings = get_settings()
    return {
        "status": "ok",
        "service": "xiaosu-domain",
        "version": VERSION,
        "env": settings.env,
        "mode": "demo" if settings.demo_mode else "standard",
        "demo_auth": settings.demo_auth,
    }


@router.get("/readyz")
def readyz() -> dict:
    settings = get_settings()
    db_ok, db_msg = _db_status()
    storage_ok, storage_msg = _storage_status()
    weknora = _weknora_status()
    ready = db_ok and storage_ok
    return {
        "status": "ready" if ready else "degraded",
        "service": "xiaosu-domain",
        "version": VERSION,
        "checks": {
            "database": {"ok": db_ok, "message": db_msg},
            "storage": {"ok": storage_ok, "message": storage_msg},
            "job_runner": {"ok": True, "backend": settings.job_backend, "message": "可替换 JobRunner 已就绪"},
            "weknora": weknora,
            "llm": {"configured": bool(settings.llm_base_url and settings.llm_model), "mode": "llm" if settings.llm_base_url and settings.llm_model else "guided"},
        },
        "degraded": not ready,
    }
