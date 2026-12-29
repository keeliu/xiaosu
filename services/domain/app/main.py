"""FastAPI 应用入口。路由在实现过程中逐步挂载。"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import get_settings
from .db import init_db
from .errors import install_exception_handlers
from .middleware import IdempotencyMiddleware, TraceIdMiddleware
from .routers import health

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("xiaosu")


def create_app() -> FastAPI:
    settings = get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        init_db()
        try:
            from .routers import health as _health  # noqa: F401
            logger.info("小塑领域服务启动：env=%s mode=%s", settings.env, "demo" if settings.demo_mode else "standard")
        except Exception:
            logger.exception("启动初始化失败")
        yield
        try:
            from .tasks import shutdown_job_runner, start_scheduler, stop_scheduler
            stop_scheduler()
            shutdown_job_runner()
        except Exception:
            pass

    app = FastAPI(
        title="小塑 AI 领域服务",
        description="需求澄清、产品匹配与同基体优化、证据与报告、知识资产、导入与治理 API",
        version="0.1.0",
        lifespan=lifespan,
    )
    install_exception_handlers(app)
    app.add_middleware(IdempotencyMiddleware)
    app.add_middleware(TraceIdMiddleware)
    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(settings.cors_origins),
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )
    app.include_router(health.router)
    _include_feature_routers(app)
    return app


def _include_feature_routers(app: FastAPI) -> None:
    """按能力挂载路由；未实现的模块在开发期跳过并由最终集成补齐。"""
    modules = [
        "governance", "customers", "requirements", "schemes", "knowledge", "masterdata", "imports",
    ]
    for name in modules:
        try:
            module = __import__(f"app.routers.{name}", fromlist=["router"])
            router = getattr(module, "router", None)
            if router is not None:
                app.include_router(router)
        except ModuleNotFoundError as exc:
            if exc.name != f"app.routers.{name}":
                raise
            logger.warning("路由模块 app.routers.%s 尚未实现，跳过挂载", name)
        except Exception:
            logger.exception("挂载路由 app.routers.%s 失败", name)
            raise


app = create_app()
