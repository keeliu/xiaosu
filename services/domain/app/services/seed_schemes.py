"""演示方案种子：使用真实匹配/报告/G1/G2 服务生成可回放的门面数据。

在 seed_demo_data() 完成核心数据后调用；若方案已存在则跳过。
生成的方案/报告与真实流程完全同源（非手工伪造的静态 JSON），便于验收报告、证据与版本。
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from ..auth import UserContext
from ..constants import DEMO_USER_IDS
from ..db import get_session_factory
from ..models import Requirement, RequirementBaseline, Scheme, User
from . import schemes as scheme_svc


def _actor(db, user_id: str) -> UserContext:
    user = db.get(User, user_id)
    if user is None:
        raise RuntimeError(f"演示用户不存在：{user_id}")
    return UserContext(
        id=user.id,
        tenant_id=user.tenant_id,
        name=user.name,
        email=user.email,
        role=user.role,
        title=user.title,
        active=user.active,
        is_demo_user=bool(user.is_demo),
    )


def _active_baseline(db, requirement: Requirement) -> RequirementBaseline | None:
    if requirement.current_baseline_id:
        row = db.get(RequirementBaseline, requirement.current_baseline_id)
        if row is not None:
            return row
    return db.scalar(
        select(RequirementBaseline)
        .where(RequirementBaseline.requirement_id == requirement.id, RequirementBaseline.is_current.is_(True))
        .order_by(RequirementBaseline.version_no.desc())
        .limit(1)
    )


def seed_flag_schemes() -> dict:
    """为 REQ-0247（R2）与 REQ-0242（R1）走通 G0→方案→G1→G2→封存；其余需求保持截断状态演示。"""
    db = get_session_factory()()
    summary: dict[str, str] = {}
    try:
        if db.scalar(select(Scheme).limit(1)) is not None:
            return {"skipped": "schemes already exist"}
        engineer = _actor(db, DEMO_USER_IDS["engineer"])
        process = _actor(db, DEMO_USER_IDS["process"])
        for code in ("REQ-0247", "REQ-0242"):
            req = db.scalar(select(Requirement).where(Requirement.code == code, Requirement.tenant_id == "tenant_demo"))
            if req is None:
                continue
            baseline = _active_baseline(db, req)
            if baseline is None:
                continue
            out = scheme_svc.create_scheme_version(
                db,
                actor=engineer,
                requirement=req,
                baseline=baseline,
                authorize_external=False,
                source="demo_seed",
                commit=True,
                raise_on_failure=True,
            )
            scheme_id = out["scheme_id"]
            scheme_svc.decide_g1(
                db, actor=engineer, scheme_id=scheme_id, decision="approved",
                comment="演示 G1：方案逻辑与证据范围已核对，同意进入工程复核（演示数据）。",
            )
            scheme_svc.decide_g2(
                db, actor=process, scheme_id=scheme_id, decision="approved",
                comment="演示 G2：配方质量衡算、工艺窗口与验证计划已复核，同意封存（演示数据，不构成生产批准）。",
            )
            summary[code] = scheme_id
        # 恢复首页最近 5 条示例顺序（方案生成会刷新 updated_at）
        now = datetime.now(timezone.utc)
        order = {
            "REQ-0247": now - timedelta(minutes=20),
            "REQ-0246": now - timedelta(days=1, hours=2),
            "REQ-0243": now - timedelta(days=1),
            "REQ-0244": now - timedelta(days=2),
            "REQ-0245": now - timedelta(days=3, hours=12),
            "REQ-0242": now - timedelta(days=5),
        }
        for code, ts in order.items():
            req = db.scalar(select(Requirement).where(Requirement.code == code, Requirement.tenant_id == "tenant_demo"))
            if req is not None:
                req.updated_at = ts
        db.commit()
        return summary
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    print(seed_flag_schemes())
