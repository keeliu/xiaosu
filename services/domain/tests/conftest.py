"""pytest 公共环境：独立临时数据目录/SQLite、演示用户与 API 客户端。"""
from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

import pytest

# 必须在导入 app 之前设置环境：测试绝不触碰开发/演示数据目录。
_TEST_ROOT = Path(tempfile.mkdtemp(prefix="xiaosu-tests-"))
os.environ["XIAOSU_ENV"] = "test"
os.environ["XIAOSU_DATA_DIR"] = str(_TEST_ROOT)
os.environ["XIAOSU_SEED_DEMO"] = "0"
os.environ["XIAOSU_DEMO_AUTH"] = "1"
os.environ["XIAOSU_DEMO_MODE"] = "1"
os.environ["XIAOSU_AUTO_MIGRATE"] = "1"
os.environ["XIAOSU_JOB_BACKEND"] = "thread"
os.environ["XIAOSU_JOB_POLL_MS"] = "15"
os.environ["XIAOSU_SECRET_KEY"] = "unit-test-secret-key-not-for-production"
os.environ["DATABASE_URL"] = "sqlite:///" + (_TEST_ROOT / "test.db").as_posix()
os.environ["WEKNORA_BASE_URL"] = ""
os.environ["WEKNORA_API_KEY"] = ""
os.environ["XIAOSU_LLM_BASE_URL"] = ""

from app.config import reset_settings_cache, get_settings  # noqa: E402
from app.constants import DEMO_USER_IDS, ROLE_LABELS  # noqa: E402
from app.db import create_all, drop_all, get_session_factory, reset_engine  # noqa: E402
from app.models import User  # noqa: E402
from app.storage import reset_storage_cache  # noqa: E402

reset_settings_cache()
reset_storage_cache()
reset_engine()

USERS = [
    ("user-admin", "李工", "li@xiaosu.demo", "admin", "平台管理员"),
    ("user-sales", "张经理", "zhang@xiaosu.demo", "sales", "销售/客户经理"),
    ("user-engineer", "王工", "wang@xiaosu.demo", "engineer", "材料工程师"),
    ("user-process", "陈工", "chen@xiaosu.demo", "process", "工艺工程师"),
    ("user-quality", "赵工", "zhao@xiaosu.demo", "quality", "质量/法规"),
    ("user-knowledge", "周老师", "zhou@xiaosu.demo", "knowledge_admin", "知识运营管理员"),
    ("user-viewer", "访客", "viewer@xiaosu.demo", "viewer", "只读访客"),
]


def seed_test_users() -> None:
    session = get_session_factory()()
    try:
        for uid, name, email, role, title in USERS:
            if session.get(User, uid) is None:
                session.add(
                    User(
                        id=uid,
                        tenant_id="tenant_demo",
                        name=name,
                        email=email,
                        role=role,
                        title=title,
                        active=True,
                        is_demo=True,
                    )
                )
        session.commit()
    finally:
        session.close()


@pytest.fixture(autouse=True)
def fresh_database():
    """每个测试独立表与基础演示用户，避免用例相互污染。"""
    drop_all()
    create_all()
    seed_test_users()
    yield
    # 清理本测试创建的临时对象目录内容（保留根目录）
    try:
        objects = get_settings().data_dir / "objects"
        if objects.exists():
            shutil.rmtree(objects, ignore_errors=True)
    except Exception:
        pass


@pytest.fixture()
def client():
    from fastapi.testclient import TestClient
    from app.main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture()
def db():
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()


def auth_headers(role: str = "admin") -> dict[str, str]:
    user_id = DEMO_USER_IDS.get(role, role)
    return {"X-Xiaosu-User": user_id}


@pytest.fixture()
def admin_headers():
    return auth_headers("admin")


@pytest.fixture()
def sales_headers():
    return auth_headers("sales")


@pytest.fixture()
def engineer_headers():
    return auth_headers("engineer")


@pytest.fixture()
def process_headers():
    return auth_headers("process")


@pytest.fixture()
def quality_headers():
    return auth_headers("quality")


@pytest.fixture()
def knowledge_headers():
    return auth_headers("knowledge_admin")


@pytest.fixture()
def viewer_headers():
    return auth_headers("viewer")


def pytest_sessionfinish(session, exitstatus):
    try:
        reset_engine()
        shutil.rmtree(_TEST_ROOT, ignore_errors=True)
    except Exception:
        pass
