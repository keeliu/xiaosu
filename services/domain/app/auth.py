"""身份、角色与权限：演示模式 / 受信网关头；服务端强制 RBAC。"""
from __future__ import annotations

from dataclasses import dataclass

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import get_settings
from .constants import DEMO_USER_IDS, NAV_ITEMS, ROLE_ADMIN, ROLE_LABELS, ROLE_PERMISSIONS
from .db import get_db
from .errors import AppError, forbidden
from .models import User
from .services.audit import write_audit


@dataclass
class UserContext:
    id: str
    tenant_id: str
    name: str
    email: str
    role: str
    title: str
    active: bool
    is_demo_user: bool

    @property
    def is_admin(self) -> bool:
        return self.role == ROLE_ADMIN

    @property
    def role_label(self) -> str:
        return ROLE_LABELS.get(self.role, self.role)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "email": self.email,
            "role": self.role,
            "role_label": self.role_label,
            "title": self.title,
            "tenant_id": self.tenant_id,
            "active": self.active,
            "is_demo": self.is_demo_user,
        }


def permissions_for_role(role: str) -> set[str]:
    perms = set(ROLE_PERMISSIONS.get(role, set()))
    if ROLE_ADMIN in ROLE_PERMISSIONS and role == ROLE_ADMIN:
        perms |= {"*"}
    return perms


def has_permission(role: str, permission: str) -> bool:
    perms = permissions_for_role(role)
    return "*" in perms or permission in perms


def user_can(user: UserContext, permission: str) -> bool:
    return has_permission(user.role, permission)


def nav_for_role(role: str) -> list[dict]:
    is_admin = role == ROLE_ADMIN
    return [dict(item, visible=not item["adminOnly"] or is_admin) for item in NAV_ITEMS]


def _resolve_actor_id(request: Request) -> str:
    settings = get_settings()
    header_user = (request.headers.get("X-Xiaosu-User") or "").strip()
    if settings.demo_auth:
        return header_user or DEMO_USER_IDS["admin"]
    # 生产模式：身份必须由受信网关/OIDC 注入，不允许客户端自行选择角色。
    if not header_user:
        raise AppError(401, "UNAUTHORIZED", "缺少受信任的身份断言，请通过企业身份登录")
    return header_user


def check_service_token(request: Request) -> None:
    settings = get_settings()
    if not settings.service_token:
        return
    provided = (request.headers.get("X-Xiaosu-Service-Token") or "").strip()
    if not provided or provided != settings.service_token:
        raise AppError(403, "FORBIDDEN", "服务调用凭据无效")


def get_current_user(request: Request, db: Session = Depends(get_db)) -> UserContext:
    check_service_token(request)
    actor_id = _resolve_actor_id(request)
    user = db.get(User, actor_id)
    if user is None:
        # 兼容 OIDC subject 映射：email 也可作为稳定映射键
        user = db.scalar(select(User).where(User.email == actor_id).limit(1))
    if user is None:
        if get_settings().demo_auth and actor_id == DEMO_USER_IDS["admin"]:
            # 空库/未 seed 的演示环境也允许默认管理员进入；由后续初始化创建实体用户。
            raise AppError(401, "UNAUTHORIZED", "演示用户尚未初始化，请先运行初始化/种子命令")
        raise AppError(401, "UNAUTHORIZED", "身份无效或用户不存在")
    if not user.active:
        raise AppError(403, "FORBIDDEN", "账号已停用")
    if request.headers.get("X-Xiaosu-User-Tenant") and request.headers.get("X-Xiaosu-User-Tenant") != user.tenant_id:
        raise AppError(403, "FORBIDDEN", "租户上下文不匹配")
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


def require_permission(permission: str):
    def _dependency(request: Request, db: Session = Depends(get_db), user: UserContext = Depends(get_current_user)) -> UserContext:
        if user_can(user, permission):
            return user
        try:
            write_audit(
                db,
                actor=user,
                action="security.access_denied",
                object_type="permission",
                object_id=permission,
                result="denied",
                summary=f"权限不足：{permission}",
                detail={"method": request.method, "path": request.url.path},
            )
            db.commit()
        except Exception:
            db.rollback()
        raise forbidden(f"权限不足：需要 {permission}")

    return _dependency


def require_admin():
    def _dependency(request: Request, db: Session = Depends(get_db), user: UserContext = Depends(get_current_user)) -> UserContext:
        if user.role == ROLE_ADMIN:
            return user
        try:
            write_audit(
                db, actor=user, action="security.access_denied", object_type="permission", object_id="admin",
                result="denied", summary="需要管理员权限",
                detail={"method": request.method, "path": request.url.path},
            )
            db.commit()
        except Exception:
            db.rollback()
        raise forbidden("需要管理员权限")

    return _dependency
