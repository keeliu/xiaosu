"""系统配置、密钥治理（只写不读）与连接器测试。

- 分组配置存放 ``SystemSetting``；整体版本号存于内部 ``config_meta`` 行（不出现在 groups 中）。
- WeKnora 连接器存放 ``ConnectorConfig(kind="weknora", name="default")``；API Key 仅密文+掩码。
- 任何响应、审计、错误信息均不包含密钥明文或带凭据的 URL。
"""
from __future__ import annotations

import copy
import inspect
import os
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import UserContext
from ..config import get_settings
from ..constants import DEFAULT_SETTINGS
from ..db_types import utcnow
from ..errors import AppError, conflict, validation_error
from ..models import ConnectorConfig, SystemSetting
from ..security import decrypt_secret, encrypt_secret, mask_secret, validate_email
from .audit import write_audit
from .governance_common import iso, is_sensitive_key, redact_secrets, safe_text

CONFIG_GROUP_NAMES = list(DEFAULT_SETTINGS.keys())
CONFIG_META_GROUP = "config_meta"
WEKNORA_KIND = "weknora"
CONNECTOR_KINDS = ("weknora", "model_gateway", "external_search")
ALLOWED_GROUPS = set(CONFIG_GROUP_NAMES)
RETRIEVAL_MODES = ("hybrid", "vector", "keyword")


# ---------------------------------------------------------------- 校验辅助
def _invalid(field: str, reason: str, message: str = "请求参数校验失败") -> AppError:
    return AppError(422, "VALIDATION_ERROR", message, f"字段 {field} 不合法：{reason}", errors=[{"field": field, "reason": reason}])


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _check_bool(value: Any, field: str) -> bool:
    if not isinstance(value, bool):
        raise _invalid(field, "expected_boolean")
    return value


def _check_str(value: Any, field: str, *, max_len: int = 500, allow_empty: bool = True) -> str:
    if not isinstance(value, str):
        raise _invalid(field, "expected_string")
    text = value.strip()
    if not allow_empty and not text:
        raise _invalid(field, "required")
    if len(text) > max_len:
        raise _invalid(field, "too_long")
    return text


def _check_int(value: Any, field: str, *, minimum: int, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        if isinstance(value, float) and value.is_integer():
            value = int(value)
        else:
            raise _invalid(field, "expected_integer")
    if value < minimum or value > maximum:
        raise _invalid(field, f"out_of_range:{minimum}-{maximum}")
    return int(value)


def _check_number(value: Any, field: str, *, minimum: float, maximum: float) -> float:
    if not _is_number(value):
        raise _invalid(field, "expected_number")
    if value < minimum or value > maximum:
        raise _invalid(field, f"out_of_range:{minimum}-{maximum}")
    return float(value)


def _check_url(value: Any, field: str, *, allow_empty: bool = True, max_len: int = 500) -> str:
    text = _check_str(value, field, max_len=max_len, allow_empty=allow_empty)
    if text and not (text.startswith("http://") or text.startswith("https://")):
        raise _invalid(field, "must_be_http_url")
    return text


# ---------------------------------------------------------------- 分组校验
def validate_group(group: str, partial: Any) -> dict:
    if group not in ALLOWED_GROUPS:
        raise _invalid(f"groups.{group}", "unknown_group")
    if not isinstance(partial, dict):
        raise _invalid(f"groups.{group}", "expected_object")
    cleaned: dict[str, Any] = {}
    for key, value in partial.items():
        field = f"{group}.{key}"
        if not isinstance(key, str) or is_sensitive_key(key):
            raise _invalid(f"groups.{group}.{key}", "secret_not_allowed", "敏感凭据不得写入分组配置，请使用连接器密钥字段")
        # 先做通用 JSON 友好性判断
        if not isinstance(value, (str, int, float, bool, list, dict, type(None))):
            raise _invalid(field, "unsupported_value")

        if group == "organization":
            if key == "tenant_name":
                cleaned[key] = _check_str(value, field, max_len=200, allow_empty=False)
            elif key == "timezone":
                tz = _check_str(value, field, max_len=64, allow_empty=False)
                try:
                    ZoneInfo(tz)
                except Exception:
                    raise _invalid(field, "invalid_timezone")
                cleaned[key] = tz
            elif key == "locale":
                cleaned[key] = _check_str(value, field, max_len=20, allow_empty=False)
            elif key == "units":
                cleaned[key] = _check_str(value, field, max_len=20, allow_empty=False)
            elif key == "report_footer":
                cleaned[key] = _check_str(value, field, max_len=500)
            elif key == "demo_banner":
                cleaned[key] = _check_bool(value, field)
            else:
                cleaned[key] = value
        elif group == "models":
            if key == "mode":
                cleaned[key] = _check_str(value, field, max_len=30, allow_empty=False)
            elif key in ("text_model", "vision_model", "embedding_model", "rerank_model"):
                cleaned[key] = _check_str(value, field, max_len=200)
            elif key == "temperature":
                cleaned[key] = _check_number(value, field, minimum=0.0, maximum=2.0)
            elif key == "timeout_s":
                cleaned[key] = _check_number(value, field, minimum=0.1, maximum=600.0)
            elif key == "max_retries":
                cleaned[key] = _check_int(value, field, minimum=0, maximum=10)
            elif key == "note":
                cleaned[key] = _check_str(value, field, max_len=1000)
            else:
                cleaned[key] = value
        elif group == "tools":
            if key == "enabled":
                if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
                    raise _invalid(field, "expected_string_list")
                cleaned[key] = [item.strip() for item in value if item.strip()]
            elif key == "timeout_s":
                cleaned[key] = _check_number(value, field, minimum=0.1, maximum=600.0)
            elif key == "max_retries":
                cleaned[key] = _check_int(value, field, minimum=0, maximum=10)
            elif key == "budget_note":
                cleaned[key] = _check_str(value, field, max_len=500)
            else:
                cleaned[key] = value
        elif group == "notifications":
            if key in ("in_app", "email_enabled", "im_enabled", "minimal_content"):
                cleaned[key] = _check_bool(value, field)
            elif key == "email_recipients":
                if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
                    raise _invalid(field, "expected_string_list")
                recipients = [item.strip() for item in value if item.strip()]
                for item in recipients:
                    if not validate_email(item):
                        raise _invalid(field, "invalid_email")
                cleaned[key] = recipients
            elif key == "im_webhook":
                cleaned[key] = _check_url(value, field)
            else:
                cleaned[key] = value
        elif group == "security":
            if key == "audit_retention_days":
                cleaned[key] = _check_int(value, field, minimum=1, maximum=3650)
            elif key == "session_timeout_minutes":
                cleaned[key] = _check_int(value, field, minimum=5, maximum=10080)
            elif key == "upload_max_mb":
                cleaned[key] = _check_int(value, field, minimum=1, maximum=1024)
            elif key == "import_sync_max_rows":
                cleaned[key] = _check_int(value, field, minimum=1, maximum=100000)
            elif key == "import_sync_max_bytes":
                cleaned[key] = _check_int(value, field, minimum=1, maximum=100 * 1024 * 1024)
            else:
                cleaned[key] = value
        elif group == "approvals":
            if key in (
                "g0_required", "g1_required", "g2_required",
                "two_person_high_risk_knowledge", "two_person_master_data",
            ):
                cleaned[key] = _check_bool(value, field)
            else:
                cleaned[key] = value
        else:  # pragma: no cover - ALLOWED_GROUPS 已限制
            cleaned[key] = value
    return cleaned


def validate_connector(payload: Any, kind: str = WEKNORA_KIND) -> dict:
    if kind != WEKNORA_KIND:
        raise _invalid(f"connectors.{kind}", "unsupported_connector")
    if not isinstance(payload, dict):
        raise _invalid("connectors.weknora", "expected_object")
    allowed = {
        "enabled", "base_url", "kb_id", "api_key", "clear_secret",
        "mcp_endpoint", "top_k", "timeout_s", "retrieval_mode", "config",
    }
    for key in payload:
        if key not in allowed:
            raise _invalid(f"connectors.weknora.{key}", "unknown_field")
    cleaned: dict[str, Any] = {}
    if "enabled" in payload:
        cleaned["enabled"] = _check_bool(payload["enabled"], "connectors.weknora.enabled")
    if "base_url" in payload:
        cleaned["base_url"] = _check_url(payload["base_url"], "connectors.weknora.base_url")
    if "kb_id" in payload:
        cleaned["kb_id"] = _check_str(payload["kb_id"], "connectors.weknora.kb_id", max_len=160)
    if "mcp_endpoint" in payload:
        cleaned["mcp_endpoint"] = _check_url(payload["mcp_endpoint"], "connectors.weknora.mcp_endpoint")
    if "top_k" in payload:
        cleaned["top_k"] = _check_int(payload["top_k"], "connectors.weknora.top_k", minimum=1, maximum=50)
    if "timeout_s" in payload:
        cleaned["timeout_s"] = _check_number(payload["timeout_s"], "connectors.weknora.timeout_s", minimum=0.1, maximum=300.0)
    if "retrieval_mode" in payload:
        mode = _check_str(payload["retrieval_mode"], "connectors.weknora.retrieval_mode", max_len=20, allow_empty=False).lower()
        if mode not in RETRIEVAL_MODES:
            raise _invalid("connectors.weknora.retrieval_mode", "unsupported_mode")
        cleaned["retrieval_mode"] = mode
    if "config" in payload:
        cfg = payload["config"]
        if not isinstance(cfg, dict):
            raise _invalid("connectors.weknora.config", "expected_object")
        for key in cfg:
            if not isinstance(key, str) or is_sensitive_key(key):
                raise _invalid(f"connectors.weknora.config.{key}", "secret_not_allowed", "密钥只能通过 api_key 字段提交")
        cleaned["config"] = copy.deepcopy(cfg)
    clear_secret = False
    if "clear_secret" in payload:
        clear_secret = _check_bool(payload["clear_secret"], "connectors.weknora.clear_secret")
    if clear_secret:
        cleaned["clear_secret"] = True
    if "api_key" in payload:
        api_key = payload["api_key"]
        if api_key is not None and not isinstance(api_key, str):
            raise _invalid("connectors.weknora.api_key", "expected_string")
        api_key = (api_key or "").strip()
        if clear_secret and api_key:
            raise _invalid("connectors.weknora.clear_secret", "conflicts_with_api_key", "clear_secret 与 api_key 不能同时提交")
        if api_key:
            if len(api_key) > 500:
                raise _invalid("connectors.weknora.api_key", "too_long")
            cleaned["api_key"] = api_key
    return cleaned


# ---------------------------------------------------------------- 读取辅助
def _setting_rows(db: Session, tenant_id: str) -> dict[str, SystemSetting]:
    rows = db.scalars(select(SystemSetting).where(SystemSetting.tenant_id == tenant_id)).all()
    return {row.group_name: row for row in rows}


def _config_version(rows: dict[str, SystemSetting]) -> int:
    versions = [1]
    for name, row in rows.items():
        versions.append(int(row.version_no or 1))
        if name == CONFIG_META_GROUP and isinstance(row.settings_json, dict):
            value = row.settings_json.get("version_no")
            if isinstance(value, int):
                versions.append(value)
    return max(versions)


def _effective_groups(rows: dict[str, SystemSetting]) -> dict[str, dict]:
    groups: dict[str, dict] = {}
    for name, defaults in DEFAULT_SETTINGS.items():
        merged = copy.deepcopy(defaults)
        row = rows.get(name)
        if row is not None and isinstance(row.settings_json, dict):
            for key, value in row.settings_json.items():
                merged[key] = value
        groups[name] = merged
    for name, row in rows.items():
        if name in groups or name == CONFIG_META_GROUP:
            continue
        groups[name] = copy.deepcopy(row.settings_json) if isinstance(row.settings_json, dict) else {}
    return groups


def _masked_env(value: str) -> str:
    return mask_secret(value) if value else ""


def _weknora_config(db: Session, tenant_id: str) -> tuple[ConnectorConfig | None, dict]:
    settings = get_settings()
    row = db.scalar(
        select(ConnectorConfig).where(
            ConnectorConfig.tenant_id == tenant_id,
            ConnectorConfig.kind == WEKNORA_KIND,
            ConnectorConfig.name == "default",
        )
    )
    cfg = dict(row.config_json or {}) if row is not None and isinstance(row.config_json, dict) else {}
    base_url = (row.base_url if row is not None and row.base_url else "") or settings.weknora_base_url
    top_k = cfg.get("top_k", 5)
    timeout_s = cfg.get("timeout_s", settings.weknora_timeout_s)
    runtime = {
        "enabled": bool(row.enabled) if row is not None else True,
        "base_url": base_url or "",
        "kb_id": cfg.get("kb_id") or settings.weknora_kb_id,
        "mcp_endpoint": cfg.get("mcp_endpoint") or "",
        "top_k": top_k if isinstance(top_k, int) else 5,
        "timeout_s": timeout_s if _is_number(timeout_s) else settings.weknora_timeout_s,
        "retrieval_mode": cfg.get("retrieval_mode") or "hybrid",
        "config_json": {k: v for k, v in cfg.items() if not is_sensitive_key(k)},
        "configured": bool(base_url),
        "last_test_status": row.last_test_status if row is not None else "unknown",
        "last_test_message": row.last_test_message if row is not None else "",
        "last_tested_at": row.last_tested_at if row is not None else None,
        "version_no": row.version_no if row is not None else 1,
    }
    if row is not None and row.secret_ciphertext:
        runtime["api_key_masked"] = row.secret_masked or "••••••••"
        runtime["secret_configured"] = True
    elif settings.weknora_api_key:
        runtime["api_key_masked"] = _masked_env(settings.weknora_api_key)
        runtime["secret_configured"] = True
    else:
        runtime["api_key_masked"] = ""
        runtime["secret_configured"] = False
    return row, runtime


def _weknora_public(runtime: dict) -> dict:
    return {
        "configured": runtime["configured"],
        "enabled": runtime["enabled"],
        "base_url": runtime["base_url"],
        "kb_id": runtime["kb_id"],
        "api_key_masked": runtime["api_key_masked"],
        "api_key_saved": runtime["secret_configured"],
        "mcp_endpoint": runtime["mcp_endpoint"],
        "top_k": runtime["top_k"],
        "timeout_s": runtime["timeout_s"],
        "retrieval_mode": runtime["retrieval_mode"],
        "last_test_status": runtime["last_test_status"],
        "last_test_message": runtime["last_test_message"],
        "last_tested_at": iso(runtime["last_tested_at"]),
        "config_json": runtime["config_json"],
        "version_no": runtime["version_no"],
    }


def _model_gateway_public(groups: dict) -> dict:
    settings = get_settings()
    base_url = settings.llm_base_url or ""
    return {
        "configured": bool(base_url),
        "enabled": bool(base_url),
        "base_url": base_url,
        "model": settings.llm_model or "",
        "mode": (groups.get("models") or {}).get("mode", "guided"),
        "api_key_masked": _masked_env(settings.llm_api_key),
        "api_key_saved": bool(settings.llm_api_key),
        "note": "模型网关由环境变量配置；未配置时使用受引导的确定性生成。",
    }


def _external_search_base_url() -> str:
    return (os.getenv("XIAOSU_SEARCH_BASE_URL") or os.getenv("EXTERNAL_SEARCH_BASE_URL") or "").strip()


def _external_search_api_key() -> str:
    return (os.getenv("XIAOSU_SEARCH_API_KEY") or os.getenv("EXTERNAL_SEARCH_API_KEY") or "").strip()


def _external_search_public() -> dict:
    base_url = _external_search_base_url()
    return {
        "configured": bool(base_url),
        "enabled": bool(base_url),
        "base_url": base_url,
        "api_key_masked": _masked_env(_external_search_api_key()),
        "api_key_saved": bool(_external_search_api_key()),
        "note": "外部检索由环境变量配置；未配置时仅使用本地证据。",
    }


def get_config(db: Session, actor: UserContext) -> dict:
    """管理员读取配置：分组与连接器，密钥只回传掩码。"""
    rows = _setting_rows(db, actor.tenant_id)
    groups = _effective_groups(rows)
    version = _config_version(rows)
    meta = rows.get(CONFIG_META_GROUP)
    updated_at = None
    updated_by = None
    if meta is not None and isinstance(meta.settings_json, dict):
        try:
            from .governance_common import parse_iso_datetime

            updated_at = parse_iso_datetime(meta.settings_json.get("updated_at"))
        except Exception:
            updated_at = None
    if updated_at is None:
        candidates = [row for name, row in rows.items() if name != CONFIG_META_GROUP]
        if candidates:
            latest = max(candidates, key=lambda r: r.updated_at or utcnow())
            updated_at = latest.updated_at
    if meta is not None:
        updated_by = meta.updated_by
    elif rows:
        latest = max((r for n, r in rows.items() if n != CONFIG_META_GROUP), key=lambda r: r.updated_at or utcnow(), default=None)
        updated_by = latest.updated_by if latest is not None else None
    _, weknora = _weknora_config(db, actor.tenant_id)
    return {
        "version_no": version,
        "version": version,
        "updated_at": iso(updated_at),
        "updated_by": updated_by,
        "groups": groups,
        "connectors": {
            "weknora": _weknora_public(weknora),
            "model_gateway": _model_gateway_public(groups),
            "external_search": _external_search_public(),
        },
    }


# ---------------------------------------------------------------- 写入
def _connector_audit_snapshot(row: ConnectorConfig | None) -> dict:
    if row is None:
        return {"exists": False}
    cfg = {k: v for k, v in (row.config_json or {}).items() if not is_sensitive_key(k)} if isinstance(row.config_json, dict) else {}
    return redact_secrets(
        {
            "exists": True,
            "enabled": bool(row.enabled),
            "base_url": row.base_url or "",
            "kb_id": cfg.get("kb_id", ""),
            "mcp_endpoint": cfg.get("mcp_endpoint", ""),
            "top_k": cfg.get("top_k"),
            "timeout_s": cfg.get("timeout_s"),
            "retrieval_mode": cfg.get("retrieval_mode"),
            "config_json": cfg,
            "key_saved": bool(row.secret_ciphertext),
        }
    )


def update_config(db: Session, actor: UserContext, payload: dict) -> dict:
    """保存配置新版本：校验 → 版本冲突（409）→ 写入 → 审计 → 提交。"""
    if not isinstance(payload, dict):
        raise validation_error("请求体必须为对象")
    settings = get_settings()
    rows = _setting_rows(db, actor.tenant_id)
    current_version = _config_version(rows)

    expected_version = payload.get("expected_version")
    if expected_version is not None and (isinstance(expected_version, bool) or not isinstance(expected_version, int)):
        raise _invalid("expected_version", "expected_integer")

    groups_payload = payload.get("groups")
    connectors_payload = payload.get("connectors")
    if groups_payload is None:
        groups_payload = {}
    if connectors_payload is None:
        connectors_payload = {}
    if not isinstance(groups_payload, dict):
        raise _invalid("groups", "expected_object")
    if not isinstance(connectors_payload, dict):
        raise _invalid("connectors", "expected_object")

    # 全量校验先行，确保无效配置不会覆盖旧有效配置。
    validated_groups: dict[str, dict] = {}
    for name, partial in groups_payload.items():
        validated_groups[name] = validate_group(name, partial)
    validated_connectors: dict[str, dict] = {}
    for name, partial in connectors_payload.items():
        validated_connectors[name] = validate_connector(partial, name)

    if expected_version is not None and int(expected_version) != current_version:
        write_audit(
            db,
            actor=actor,
            action="config.update",
            object_type="config",
            object_id=str(current_version),
            object_version=current_version,
            result="conflict",
            summary=f"配置保存冲突：期望版本 {expected_version}，当前版本 {current_version}",
            detail={
                "expected_version": expected_version,
                "current_version": current_version,
                "groups": sorted(validated_groups),
                "connector": bool(validated_connectors),
            },
        )
        db.commit()
        raise conflict(
            "VERSION_CONFLICT",
            f"配置已被更新，当前版本为 {current_version}，请刷新后重试",
            "expected_version 与当前生效版本不一致，未写入任何变更",
            errors=[{"field": "expected_version", "reason": "version_conflict", "current_version": current_version}],
        )

    new_version = current_version + 1
    now = utcnow()
    before_groups = _effective_groups(rows)
    before_connector: dict | None = None
    after_connector: dict | None = None
    key_action = "unchanged"

    try:
        for name, partial in validated_groups.items():
            row = rows.get(name)
            if row is None:
                row = SystemSetting(tenant_id=actor.tenant_id, group_name=name, version_no=new_version)
                db.add(row)
            merged = dict(before_groups.get(name) or {})
            merged.update(partial)
            row.settings_json = merged
            row.version_no = new_version
            row.updated_by = actor.id

        if validated_connectors:
            c = validated_connectors[WEKNORA_KIND]
            row = db.scalar(
                select(ConnectorConfig).where(
                    ConnectorConfig.tenant_id == actor.tenant_id,
                    ConnectorConfig.kind == WEKNORA_KIND,
                    ConnectorConfig.name == "default",
                )
            )
            before_connector = _connector_audit_snapshot(row)
            if row is None:
                row = ConnectorConfig(
                    tenant_id=actor.tenant_id, kind=WEKNORA_KIND, name="default",
                    base_url="", config_json={}, enabled=True, version_no=new_version,
                )
                db.add(row)
            if "enabled" in c:
                row.enabled = c["enabled"]
            if "base_url" in c:
                row.base_url = c["base_url"]
            cfg = dict(row.config_json or {}) if isinstance(row.config_json, dict) else {}
            if "config" in c:
                for key, value in c["config"].items():
                    if not is_sensitive_key(key):
                        cfg[key] = value
            for key in ("kb_id", "mcp_endpoint", "top_k", "timeout_s", "retrieval_mode"):
                if key in c:
                    cfg[key] = c[key]
            cfg = {k: v for k, v in cfg.items() if not is_sensitive_key(k)}
            row.config_json = cfg
            if c.get("clear_secret"):
                row.secret_ciphertext = None
                row.secret_masked = ""
                key_action = "cleared"
            elif c.get("api_key"):
                plaintext = c["api_key"]
                row.secret_ciphertext = encrypt_secret(plaintext, settings.secret_key)
                row.secret_masked = mask_secret(plaintext)
                key_action = "rotated"
            row.version_no = new_version
            row.updated_by = actor.id
            after_connector = _connector_audit_snapshot(row)

        meta = rows.get(CONFIG_META_GROUP)
        if meta is None:
            meta = SystemSetting(tenant_id=actor.tenant_id, group_name=CONFIG_META_GROUP)
            db.add(meta)
        meta.settings_json = {"version_no": new_version, "updated_at": iso(now)}
        meta.version_no = new_version
        meta.updated_by = actor.id
        meta.updated_at = now

        changed_groups = sorted(validated_groups)
        detail = {
            "version": new_version,
            "previous_version": current_version,
            "changed_groups": changed_groups,
            "groups": {
                "before": {name: before_groups.get(name, {}) for name in changed_groups},
                "after": {
                    name: {**(before_groups.get(name) or {}), **validated_groups[name]}
                    for name in changed_groups
                },
            },
            "connector": {"before": before_connector, "after": after_connector},
            "key_action": key_action,
        }
        write_audit(
            db,
            actor=actor,
            action="config.update",
            object_type="config",
            object_id=str(new_version),
            object_version=new_version,
            summary=f"更新系统配置 v{new_version}（分组：{', '.join(changed_groups) or '无'}；连接器：{'是' if validated_connectors else '否'}）",
            detail=redact_secrets(detail),
        )
        db.commit()
    except AppError:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise
    return get_config(db, actor)


# ---------------------------------------------------------------- 连接测试
def _probe_http(url: str, *, headers: dict | None = None, timeout: float = 3.0, label: str = "服务") -> dict:
    """轻量 GET 探测；返回 {ok,status,message,http_status}，消息不含 URL/凭据。"""
    try:
        import httpx
    except Exception:  # pragma: no cover
        return {"ok": False, "status": "error", "message": f"{label} 探测组件不可用", "http_status": None}
    try:
        with httpx.Client(timeout=timeout, follow_redirects=False) as client:
            resp = client.get(url, headers=headers or {})
        code = int(resp.status_code)
        if 200 <= code < 300:
            return {"ok": True, "status": "ok", "message": f"{label} 可达（HTTP {code}）", "http_status": code}
        if code in (401, 403):
            return {"ok": False, "status": "auth_failed", "message": f"{label} 认证失败（HTTP {code}）", "http_status": code}
        return {"ok": False, "status": "unreachable", "message": f"{label} 返回 HTTP {code}", "http_status": code}
    except httpx.TimeoutException:
        return {"ok": False, "status": "timeout", "message": f"{label} 连接超时", "http_status": None}
    except Exception:
        return {"ok": False, "status": "unreachable", "message": f"{label} 连接失败（网络不可达或地址无效）", "http_status": None}


def _normalize_adapter_result(result: Any) -> dict:
    if isinstance(result, dict):
        ok = bool(result.get("ok", result.get("success", result.get("reachable", False))))
        status = str(result.get("status") or ("ok" if ok else "failed"))
        message = result.get("message") or result.get("detail") or result.get("reason") or ("连接正常" if ok else "连接失败")
        out = {
            "ok": ok,
            "status": status,
            "message": safe_text(message, 300),
        }
        details = result.get("details")
        if isinstance(details, (dict, list)):
            out["details"] = redact_secrets(details)
        else:
            # 适配器（app.services.weknora）返回的额外排障字段：只保留安全的非凭据项
            safe_keys = (
                "reachable", "authenticated", "version", "kb_name", "mode", "mock",
                "base_url_masked", "kb_id", "degraded", "http_status",
            )
            extra = {key: result[key] for key in safe_keys if key in result}
            if extra:
                out["details"] = redact_secrets(extra)
        return out
    if isinstance(result, bool):
        return {"ok": result, "status": "ok" if result else "failed", "message": "连接正常" if result else "连接失败"}
    return {"ok": False, "status": "error", "message": "连接测试返回了无法识别的结果"}


def _call_weknora_adapter(runtime: dict, timeout: float, *, db: Session | None = None, tenant_id: str | None = None) -> dict | None:
    """若 WeKnora 适配器提供 test_connection，则按签名懒加载调用；否则返回 None。"""
    try:
        from . import weknora as adapter  # type: ignore
    except Exception:
        return None
    fn = getattr(adapter, "test_connection", None)
    if not callable(fn):
        return None
    settings = get_settings()
    secret = runtime.get("_api_key") or ""
    candidates = {
        "base_url": runtime.get("base_url") or "",
        "api_key": secret,
        "kb_id": runtime.get("kb_id") or "",
        "timeout_s": timeout,
        "mock": settings.weknora_mock,
        "enabled": runtime.get("enabled", True),
        "db": db,
        "tenant_id": tenant_id or "",
    }
    kwargs: dict[str, Any] = {}
    try:
        sig = inspect.signature(fn)
    except (TypeError, ValueError):
        sig = None
    if sig is not None:
        for name, param in sig.parameters.items():
            if param.kind in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD):
                continue
            if name in candidates:
                kwargs[name] = candidates[name]
            elif param.default is inspect.Parameter.empty:
                # 未知必填参数：交给适配器默认路径（不传参）尝试
                kwargs = {}
                break
    try:
        result = fn(**kwargs)
    except Exception as exc:
        return {"ok": False, "status": "error", "message": safe_text(f"WeKnora 适配器测试失败：{type(exc).__name__}: {exc}", 300)}
    return _normalize_adapter_result(result)


def _test_weknora(db: Session, actor: UserContext) -> dict:
    settings = get_settings()
    row, runtime = _weknora_config(db, actor.tenant_id)
    base_url = runtime["base_url"]
    if not base_url:
        return {"ok": False, "status": "not_configured", "message": "未配置 WeKnora 服务地址/密钥，使用本地证据模式"}
    # 运行时密钥：DB 密文优先，其次环境变量；仅用于请求，绝不回传。
    api_key = ""
    if row is not None and row.secret_ciphertext:
        api_key = decrypt_secret(row.secret_ciphertext, settings.secret_key) or ""
    if not api_key:
        api_key = settings.weknora_api_key or ""
    runtime["_api_key"] = api_key
    timeout = min(float(runtime.get("timeout_s") or 3.0), 3.0)
    adapter_result = _call_weknora_adapter(runtime, timeout, db=db, tenant_id=actor.tenant_id)
    if adapter_result is not None:
        return adapter_result
    if settings.weknora_mock:
        return {"ok": True, "status": "ok", "message": "WeKnora Mock 模式连接正常（未访问真实服务）"}
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    probe = _probe_http(base_url.rstrip("/") + "/health", headers=headers, timeout=timeout, label="WeKnora")
    return {"ok": probe["ok"], "status": probe["status"], "message": probe["message"], "details": {"http_status": probe["http_status"]}}


def _test_model_gateway() -> dict:
    settings = get_settings()
    base_url = settings.llm_base_url
    if not base_url:
        return {"ok": False, "status": "not_configured", "message": "未配置模型网关，使用受引导的确定性生成模式"}
    headers = {"Authorization": f"Bearer {settings.llm_api_key}"} if settings.llm_api_key else {}
    probe = _probe_http(base_url.rstrip("/") + "/models", headers=headers, timeout=3.0, label="模型网关")
    return {
        "ok": probe["ok"], "status": probe["status"], "message": probe["message"],
        "details": {"http_status": probe["http_status"], "model": settings.llm_model or ""},
    }


def _test_external_search() -> dict:
    base_url = _external_search_base_url()
    if not base_url:
        return {"ok": False, "status": "not_configured", "message": "未配置外部检索数据源，使用本地证据模式"}
    api_key = _external_search_api_key()
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    probe = _probe_http(base_url, headers=headers, timeout=3.0, label="外部检索")
    return {"ok": probe["ok"], "status": probe["status"], "message": probe["message"], "details": {"http_status": probe["http_status"]}}


def test_connector(db: Session, actor: UserContext, kind: str) -> dict:
    """测试连接：返回可达性/认证状态/脱敏原因，不回传密钥；结果写审计。"""
    if kind not in CONNECTOR_KINDS:
        raise _invalid("kind", "unsupported_connector", "仅支持 weknora、model_gateway、external_search")
    if kind == WEKNORA_KIND:
        outcome = _test_weknora(db, actor)
    elif kind == "model_gateway":
        outcome = _test_model_gateway()
    else:
        outcome = _test_external_search()
    outcome.setdefault("ok", False)
    outcome.setdefault("status", "error")
    outcome.setdefault("message", "")
    outcome["message"] = safe_text(outcome["message"], 300)
    now = utcnow()
    if kind == WEKNORA_KIND:
        row = db.scalar(
            select(ConnectorConfig).where(
                ConnectorConfig.tenant_id == actor.tenant_id,
                ConnectorConfig.kind == WEKNORA_KIND,
                ConnectorConfig.name == "default",
            )
        )
        if row is None:
            row = ConnectorConfig(
                tenant_id=actor.tenant_id, kind=WEKNORA_KIND, name="default",
                base_url="", config_json={}, enabled=True, version_no=1,
            )
            db.add(row)
        row.last_test_status = outcome["status"]
        row.last_test_message = outcome["message"]
        row.last_tested_at = now
    write_audit(
        db,
        actor=actor,
        action="config.connector_test",
        object_type="connector",
        object_id=kind,
        result="success" if outcome["ok"] else "failed",
        summary=f"连接器测试：{kind} → {outcome['status']}",
        detail={
            "kind": kind,
            "ok": bool(outcome["ok"]),
            "status": outcome["status"],
            "message": outcome["message"],
            "details": redact_secrets(outcome.get("details") or {}),
        },
    )
    db.commit()
    result = {
        "kind": kind,
        "ok": bool(outcome["ok"]),
        "status": outcome["status"],
        "message": outcome["message"],
    }
    if outcome.get("details") is not None:
        result["details"] = redact_secrets(outcome["details"])
    return result
