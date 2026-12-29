"""小塑 AI 领域服务配置。所有外部依赖均可通过环境变量配置；默认本地演示模式。"""
from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SERVICE_ROOT = Path(__file__).resolve().parents[1]


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    try:
        return int(raw) if raw not in (None, "") else default
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    try:
        return float(raw) if raw not in (None, "") else default
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    env: str
    data_dir: Path
    database_url: str
    auto_migrate: bool
    seed_demo: bool
    demo_auth: bool
    demo_mode: bool
    service_token: str
    secret_key: str
    upload_max_mb: int
    import_sync_max_rows: int
    import_sync_max_bytes: int
    import_max_rows: int
    yield_tolerance: float
    job_backend: str
    job_concurrency: int
    job_poll_ms: int
    scheduler_enabled: bool
    weknora_base_url: str
    weknora_api_key: str
    weknora_kb_id: str
    weknora_timeout_s: float
    weknora_mock: bool
    llm_base_url: str
    llm_api_key: str
    llm_model: str
    ocr_enabled: bool
    cors_origins: tuple[str, ...] = field(default_factory=tuple)
    public_base_url: str = ""

    @property
    def production(self) -> bool:
        return self.env == "production"

    @property
    def demo_tenant_id(self) -> str:
        return "tenant_demo"


def _load_secret(data_dir: Path) -> str:
    env_secret = os.getenv("XIAOSU_SECRET_KEY", "").strip()
    if env_secret:
        return env_secret
    data_dir.mkdir(parents=True, exist_ok=True)
    key_file = data_dir / "secret.key"
    if key_file.exists():
        value = key_file.read_text(encoding="utf-8").strip()
        if value:
            return value
    value = secrets.token_urlsafe(48)
    key_file.write_text(value, encoding="utf-8")
    try:
        os.chmod(key_file, 0o600)
    except OSError:
        pass
    return value


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    env = os.getenv("XIAOSU_ENV", "development").strip().lower() or "development"
    default_data = REPO_ROOT / "data" / "runtime"
    data_dir = Path(os.getenv("XIAOSU_DATA_DIR", str(default_data))).expanduser().resolve()
    data_dir.mkdir(parents=True, exist_ok=True)
    default_db = "sqlite:///" + (data_dir / "xiaosu.db").as_posix()
    database_url = os.getenv("DATABASE_URL", default_db).strip() or default_db
    auto_migrate = _env_bool("XIAOSU_AUTO_MIGRATE", env != "production")
    seed_demo = _env_bool("XIAOSU_SEED_DEMO", env == "development")
    demo_auth = _env_bool("XIAOSU_DEMO_AUTH", env != "production")
    demo_mode = _env_bool("XIAOSU_DEMO_MODE", env == "development")
    cors_raw = os.getenv("XIAOSU_CORS_ORIGINS", "").strip()
    return Settings(
        env=env,
        data_dir=data_dir,
        database_url=database_url,
        auto_migrate=auto_migrate,
        seed_demo=seed_demo,
        demo_auth=demo_auth,
        demo_mode=demo_mode,
        service_token=os.getenv("XIAOSU_SERVICE_TOKEN", "").strip(),
        secret_key=_load_secret(data_dir),
        upload_max_mb=_env_int("XIAOSU_UPLOAD_MAX_MB", 50),
        import_sync_max_rows=_env_int("XIAOSU_IMPORT_SYNC_MAX_ROWS", 500),
        import_sync_max_bytes=_env_int("XIAOSU_IMPORT_SYNC_MAX_BYTES", 5 * 1024 * 1024),
        import_max_rows=_env_int("XIAOSU_IMPORT_MAX_ROWS", 20000),
        yield_tolerance=_env_float("XIAOSU_YIELD_TOLERANCE", 0.1),
        job_backend=os.getenv("XIAOSU_JOB_BACKEND", "thread").strip().lower() or "thread",
        job_concurrency=max(1, _env_int("XIAOSU_JOB_CONCURRENCY", 2)),
        job_poll_ms=max(10, _env_int("XIAOSU_JOB_POLL_MS", 120)),
        scheduler_enabled=_env_bool("XIAOSU_SCHEDULER_ENABLED", env == "production"),
        weknora_base_url=os.getenv("WEKNORA_BASE_URL", "").strip(),
        weknora_api_key=os.getenv("WEKNORA_API_KEY", "").strip(),
        weknora_kb_id=os.getenv("WEKNORA_KB_ID", "2f472cee-d30d-426f-8510-740277e8ba80").strip(),
        weknora_timeout_s=_env_float("WEKNORA_TIMEOUT_S", 8.0),
        weknora_mock=_env_bool("WEKNORA_MOCK", False),
        llm_base_url=os.getenv("XIAOSU_LLM_BASE_URL", "").strip(),
        llm_api_key=os.getenv("XIAOSU_LLM_API_KEY", "").strip(),
        llm_model=os.getenv("XIAOSU_LLM_MODEL", "").strip(),
        ocr_enabled=_env_bool("XIAOSU_OCR_ENABLED", False),
        cors_origins=tuple(x.strip() for x in cors_raw.split(",") if x.strip()),
        public_base_url=os.getenv("XIAOSU_PUBLIC_BASE_URL", "").strip(),
    )


def reset_settings_cache() -> None:
    get_settings.cache_clear()


def available_roles() -> list[str]:
    return ["admin", "sales", "engineer", "process", "quality", "knowledge_admin", "viewer"]
