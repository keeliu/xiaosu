"""WeKnora 适配层（端口）：配置读取、连接测试、文档同步、检索与显式降级。

- 仅后端访问 WeKnora；API Key 从加密的 ConnectorConfig 或环境变量读取，绝不下发/落日志。
- 真实 REST 路径以部署实例 OpenAPI 为准：默认给出 WeKnora 公开接口的合理路径，并允许通过
  ConnectorConfig.config_json（upload_path/search_path/health_path/kb_list_path/delete_path）
  覆盖；对未验证的路径保持可配置而不是硬编码为唯一事实。
- `WEKNORA_MOCK=1` 或连接器 config_json.mock=true 时使用 Mock 适配器，便于离线契约测试。
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from urllib.parse import urlsplit

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db_types import utcnow
from ..models import ConnectorConfig
from ..security import decrypt_secret, mask_secret
from ..storage import get_storage

DEFAULT_SEARCH_PATH = "/api/v1/knowledge-search"
DEFAULT_KB_LIST_PATH = "/api/v1/knowledge-bases"
DEFAULT_UPLOAD_PATH = "/api/v1/knowledge-bases/{kb_id}/knowledge/file"
DEFAULT_DELETE_PATH = "/api/v1/knowledge-bases/{kb_id}/knowledge/{doc_id}"
DEFAULT_HEALTH_PATHS = ("/api/v1/health", "/health")


def _text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def mask_base_url(url: str | None) -> str:
    """只展示协议、主机与端口；隐藏路径/查询/凭据。"""
    raw = _text(url)
    if not raw:
        return ""
    if "://" not in raw:
        raw = "http://" + raw
    try:
        parts = urlsplit(raw)
    except ValueError:
        return "***"
    host = parts.hostname or "***"
    port = f":{parts.port}" if parts.port else ""
    return f"{parts.scheme or 'http'}://{host}{port}/***"


@dataclass
class WeKnoraConfig:
    base_url: str = ""
    api_key: str = ""
    kb_id: str = ""
    top_k: int = 5
    timeout_s: float = 8.0
    mock: bool = False
    enabled: bool = True
    source: str = "none"  # connector | env | mock | none
    connector_id: str | None = None
    last_test_status: str = "unknown"
    last_test_message: str = ""
    upload_path: str = ""
    search_path: str = ""
    delete_path: str = ""
    kb_list_path: str = ""
    health_paths: tuple[str, ...] = ()
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def configured(self) -> bool:
        return bool(self.base_url or self.mock)

    @property
    def active(self) -> bool:
        return bool(self.configured and self.enabled)

    @property
    def mode(self) -> str:
        if self.mock:
            return "mock"
        if self.base_url:
            return "rest"
        return "none"


def _pick(row: ConnectorConfig | None, cfg: dict[str, Any], keys: tuple[str, ...], default: Any = None) -> Any:
    for key in keys:
        value = cfg.get(key)
        if value not in (None, ""):
            return value
    if row is not None:
        for key in keys:
            value = getattr(row, key, None)
            if value not in (None, ""):
                return value
    return default


def _find_connector_row(db: Session | None, tenant_id: str) -> ConnectorConfig | None:
    if db is None:
        return None
    rows = list(
        db.scalars(
            select(ConnectorConfig).where(
                ConnectorConfig.tenant_id == tenant_id, ConnectorConfig.kind == "weknora"
            )
        ).all()
    )
    if not rows:
        return None
    for preferred in ("default", "weknora", "main"):
        for row in rows:
            if row.name == preferred:
                return row
    return rows[0]


def load_config(db: Session | None = None, tenant_id: str = "tenant_demo") -> WeKnoraConfig:
    """合并 ConnectorConfig（优先）与环境变量；任何错误均降级为未配置，不抛异常。"""
    settings = get_settings()
    row: ConnectorConfig | None = None
    try:
        row = _find_connector_row(db, tenant_id)
    except Exception:
        row = None
    cfg: dict[str, Any] = dict(row.config_json or {}) if row is not None else {}
    paths_cfg = cfg.get("paths") if isinstance(cfg.get("paths"), dict) else {}

    env_base = _text(settings.weknora_base_url)
    row_base = _text(row.base_url) if row is not None else ""
    cfg_base = _text(cfg.get("base_url") or cfg.get("baseUrl")) or _text(paths_cfg.get("base_url"))
    base_url = row_base or cfg_base or env_base

    env_key = _text(settings.weknora_api_key)
    api_key = ""
    if row is not None and row.secret_ciphertext:
        try:
            api_key = _text(decrypt_secret(row.secret_ciphertext, settings.secret_key))
        except Exception:
            api_key = ""
    if not api_key:
        api_key = _text(cfg.get("api_key") or cfg.get("apiKey")) or env_key

    kb_id = _text(
        cfg.get("kb_id") or cfg.get("knowledge_base_id") or cfg.get("kbId") or paths_cfg.get("kb_id")
    ) or _text(settings.weknora_kb_id)

    mock_flag = False
    for key in ("mock", "weknora_mock"):
        value = cfg.get(key)
        if value is not None:
            mock_flag = value if isinstance(value, bool) else _text(value).lower() in {"1", "true", "yes", "on"}
            break
    mock = bool(settings.weknora_mock or mock_flag)

    try:
        top_k = int(cfg.get("top_k") or cfg.get("topK") or 5)
    except (TypeError, ValueError):
        top_k = 5
    top_k = max(1, min(20, top_k))
    try:
        timeout_s = float(cfg.get("timeout_s") or cfg.get("timeout") or settings.weknora_timeout_s)
    except (TypeError, ValueError):
        timeout_s = float(settings.weknora_timeout_s)
    timeout_s = max(0.5, min(120.0, timeout_s))

    enabled = True if row is None else bool(row.enabled)
    if mock:
        source = "mock"
    elif row is not None and (row_base or cfg_base or kb_id):
        source = "connector"
    elif env_base:
        source = "env"
    elif row is not None:
        source = "connector"
    else:
        source = "none"

    def _path(key: str, default: str = "") -> str:
        return _text(cfg.get(key) or paths_cfg.get(key) or default)

    health_paths_raw = cfg.get("health_paths") or paths_cfg.get("health_paths")
    if isinstance(health_paths_raw, str):
        health_paths = tuple(p.strip() for p in health_paths_raw.split(",") if p.strip())
    elif isinstance(health_paths_raw, (list, tuple)):
        health_paths = tuple(_text(p) for p in health_paths_raw if _text(p))
    else:
        health_paths = ()
    if not health_paths and _text(cfg.get("health_path") or paths_cfg.get("health_path")):
        health_paths = (_text(cfg.get("health_path") or paths_cfg.get("health_path")),)

    extra = {
        "mcp_endpoint": _text(cfg.get("mcp_endpoint") or paths_cfg.get("mcp_endpoint")),
        "mcp_readonly": True,
        "api_key_masked": mask_secret(api_key) if api_key else "",
        "has_api_key": bool(api_key),
        "search_extra": cfg.get("search_extra") if isinstance(cfg.get("search_extra"), dict) else None,
    }
    return WeKnoraConfig(
        base_url=base_url,
        api_key=api_key,
        kb_id=kb_id,
        top_k=top_k,
        timeout_s=timeout_s,
        mock=mock,
        enabled=enabled,
        source=source,
        connector_id=row.id if row is not None else None,
        last_test_status=_text(row.last_test_status) if row is not None else "unknown",
        last_test_message=_text(row.last_test_message) if row is not None else "",
        upload_path=_path("upload_path"),
        search_path=_path("search_path"),
        delete_path=_path("delete_path"),
        kb_list_path=_path("kb_list_path"),
        health_paths=health_paths,
        extra=extra,
    )


def _url(base_url: str, path: str) -> str:
    base = (base_url or "").rstrip("/")
    if path.startswith("http://") or path.startswith("https://"):
        return path
    if base.endswith("/api/v1") and path.startswith("/api/v1"):
        return base + path[len("/api/v1"):]
    return base + "/" + path.lstrip("/")


def _extract_list(payload: Any) -> list[Any]:
    """从 WeKnora 可能的分页包装中提取记录列表。"""
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in ("data", "records", "results", "items", "list", "knowledge"):
            if key not in payload:
                continue
            value = payload[key]
            if isinstance(value, list):
                return value
            if isinstance(value, dict):
                for inner in ("records", "results", "items", "list", "data", "knowledge"):
                    if isinstance(value.get(inner), list):
                        return value[inner]
    return []


def _extract_doc_id(payload: Any) -> str:
    if not isinstance(payload, dict):
        return ""
    candidates: list[Any] = [payload]
    data = payload.get("data")
    if isinstance(data, dict):
        candidates.append(data)
        if isinstance(data.get("knowledge"), dict):
            candidates.append(data["knowledge"])
    for item in candidates:
        if not isinstance(item, dict):
            continue
        for key in ("id", "knowledge_id", "doc_id", "document_id", "file_id"):
            value = item.get(key)
            if isinstance(value, (str, int)) and str(value).strip():
                return str(value).strip()
    return ""


def _safe_error_text(response: httpx.Response, limit: int = 240) -> str:
    """提取错误信息但避免回显任何密钥/凭据。"""
    text = ""
    try:
        body = response.json()
        if isinstance(body, dict):
            for key in ("message", "error", "msg", "detail"):
                value = body.get(key)
                if value:
                    text = str(value)
                    break
        else:
            text = str(body)
    except Exception:
        text = (response.text or "")[:limit]
    text = " ".join(text.split())[:limit]
    for marker in ("api_key", "apikey", "x-api-key", "authorization", "bearer", "secret"):
        lowered = text.lower()
        idx = lowered.find(marker)
        if idx >= 0:
            text = text[:idx] + "[已隐藏]"
    return text


class WeKnoraAdapter:
    """适配器基类/端口。"""

    mode = "none"

    def __init__(self, config: WeKnoraConfig):
        self.config = config

    @property
    def adapter_mode(self) -> str:
        return self.config.mode

    def status(self) -> dict[str, Any]:
        return connection_info(self.config)

    def health(self) -> dict[str, Any]:  # pragma: no cover - 由子类实现
        raise NotImplementedError

    def test_connection(self) -> dict[str, Any]:
        result = self.health()
        result["last_test_status"] = "ok" if result.get("ok") else "failed"
        result["last_test_message"] = result.get("message", "")
        result["checked_at"] = utcnow().isoformat()
        result["base_url_masked"] = mask_base_url(self.config.base_url)
        result["kb_id"] = self.config.kb_id
        result["mode"] = self.config.mode
        result["mock"] = bool(self.config.mock)
        return result

    def sync_asset(self, asset, chunks=None) -> dict[str, Any]:  # pragma: no cover
        raise NotImplementedError

    def delete_asset(self, doc_id: str) -> dict[str, Any]:  # pragma: no cover
        raise NotImplementedError

    def search(self, query: str, top_k: int = 5, filters: dict[str, Any] | None = None) -> dict[str, Any]:  # pragma: no cover
        raise NotImplementedError


class UnconfiguredAdapter(WeKnoraAdapter):
    mode = "none"

    def _message(self) -> str:
        if not self.config.configured:
            return "WeKnora 未配置：使用本地已发布证据，显式降级"
        if not self.config.enabled:
            return "WeKnora 连接已禁用：使用本地已发布证据，显式降级"
        return "WeKnora 不可用：使用本地已发布证据，显式降级"

    def health(self) -> dict[str, Any]:
        return {
            "ok": False,
            "reachable": False,
            "authenticated": False,
            "version": "",
            "kb_name": "",
            "message": self._message(),
            "degraded": True,
            "mode": "none",
            "mock": False,
        }

    def sync_asset(self, asset, chunks=None) -> dict[str, Any]:
        return {"ok": False, "doc_id": "", "kb_id": self.config.kb_id, "message": self._message(), "degraded": True}

    def delete_asset(self, doc_id: str) -> dict[str, Any]:
        return {"ok": False, "message": self._message(), "degraded": True}

    def search(self, query: str, top_k: int = 5, filters: dict[str, Any] | None = None) -> dict[str, Any]:
        return {"ok": False, "items": [], "message": self._message(), "degraded": True}


class MockWeKnoraAdapter(WeKnoraAdapter):
    """离线 Mock：健康检查/同步返回确定结果，不访问网络、不伪造外部检索命中。"""

    mode = "mock"

    def health(self) -> dict[str, Any]:
        kb = self.config.kb_id or "mock-kb"
        return {
            "ok": True,
            "reachable": True,
            "authenticated": True,
            "version": "mock-1.0",
            "kb_name": f"小塑演示知识库（Mock · {kb}）",
            "kb_id": self.config.kb_id,
            "message": "WeKnora Mock 连接正常（未访问真实实例）",
            "degraded": False,
            "mode": "mock",
            "mock": True,
        }

    def sync_asset(self, asset, chunks=None) -> dict[str, Any]:
        kb = self.config.kb_id or "mock-kb"
        doc_id = f"mock-doc-{asset.asset_key}-v{asset.version_no}"
        return {
            "ok": True,
            "doc_id": doc_id,
            "kb_id": kb,
            "indexed_at": utcnow(),
            "message": "WeKnora Mock 同步成功（仅记录映射，未写入真实索引）",
            "mock": True,
        }

    def delete_asset(self, doc_id: str) -> dict[str, Any]:
        return {"ok": True, "message": "WeKnora Mock 已移除文档映射", "mock": True}

    def search(self, query: str, top_k: int = 5, filters: dict[str, Any] | None = None) -> dict[str, Any]:
        return {
            "ok": True,
            "items": [],
            "total": 0,
            "message": "WeKnora Mock 检索未接入外部索引；本地已发布证据为权威来源",
            "mock": True,
        }


class RestWeKnoraAdapter(WeKnoraAdapter):
    """真实 REST 适配器；路径可通过配置覆盖。任何网络失败都转为结构化失败结果。"""

    mode = "rest"

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/json"}
        if self.config.api_key:
            # WeKnora 公开接口使用 X-API-Key；同时携带 Bearer 以兼容网关鉴权。密钥仅存在于服务端。
            headers["X-API-Key"] = self.config.api_key
            headers["Authorization"] = f"Bearer {self.config.api_key}"
        return headers

    def _client(self) -> httpx.Client:
        return httpx.Client(timeout=self.config.timeout_s, follow_redirects=False)

    def _health_paths(self) -> tuple[str, ...]:
        return self.config.health_paths or DEFAULT_HEALTH_PATHS

    def health(self) -> dict[str, Any]:
        base = self.config.base_url
        if not base:
            return {
                "ok": False, "reachable": False, "authenticated": False, "version": "", "kb_name": "",
                "message": "WeKnora 未配置 base_url", "degraded": True, "mode": "rest", "mock": False,
            }
        last_error = "无法连接 WeKnora"
        reachable = False
        with self._client() as client:
            for path in self._health_paths():
                try:
                    response = client.get(_url(base, path), headers=self._headers())
                except Exception as exc:  # 网络错误/超时
                    last_error = f"WeKnora 不可达：{type(exc).__name__}"
                    continue
                reachable = True
                if response.status_code == 404:
                    continue
                if response.status_code in (401, 403):
                    return {
                        "ok": False, "reachable": True, "authenticated": False, "version": "", "kb_name": "",
                        "message": "WeKnora 认证失败，请检查服务端 API Key", "degraded": True,
                        "mode": "rest", "mock": False,
                    }
                if response.status_code >= 500:
                    last_error = f"WeKnora 健康检查失败（HTTP {response.status_code}）"
                    continue
                if response.status_code >= 400:
                    last_error = f"WeKnora 健康检查异常（HTTP {response.status_code}）"
                    continue
                version, kb_name = self._parse_health(response)
                if not kb_name:
                    kb_name = self._probe_kb_name(client)
                return {
                    "ok": True, "reachable": True, "authenticated": True, "version": version, "kb_name": kb_name,
                    "message": "WeKnora 连接正常", "degraded": False, "mode": "rest", "mock": False,
                }
            # 健康端点不可用/未验证时，以知识库列表作为认证与可达性探测
            kb_list_path = self.config.kb_list_path or DEFAULT_KB_LIST_PATH
            try:
                response = client.get(_url(base, kb_list_path), headers=self._headers())
                reachable = True
                if response.status_code in (401, 403):
                    return {
                        "ok": False, "reachable": True, "authenticated": False, "version": "", "kb_name": "",
                        "message": "WeKnora 认证失败，请检查服务端 API Key", "degraded": True,
                        "mode": "rest", "mock": False,
                    }
                if response.status_code == 200:
                    kb_name = self._extract_kb_name(response)
                    return {
                        "ok": True, "reachable": True, "authenticated": True, "version": "", "kb_name": kb_name,
                        "message": "WeKnora 可达且认证通过（健康端点未返回标准响应，已用知识库列表探测）",
                        "degraded": False, "mode": "rest", "mock": False,
                    }
                last_error = f"WeKnora 探测失败（HTTP {response.status_code}）"
            except Exception as exc:
                last_error = f"WeKnora 不可达：{type(exc).__name__}"
        return {
            "ok": False, "reachable": reachable, "authenticated": False, "version": "", "kb_name": "",
            "message": last_error, "degraded": True, "mode": "rest", "mock": False,
        }

    def _parse_health(self, response: httpx.Response) -> tuple[str, str]:
        version = ""
        kb_name = ""
        headers = response.headers
        for key in ("x-weknora-version", "x-version", "server-version"):
            if headers.get(key):
                version = _text(headers.get(key))
                break
        try:
            body = response.json()
        except Exception:
            return version, kb_name
        if not isinstance(body, dict):
            return version, kb_name
        for key in ("version", "server_version"):
            if body.get(key):
                version = _text(body.get(key))
                break
        data = body.get("data") if isinstance(body.get("data"), dict) else body
        if isinstance(data, dict):
            for key in ("version", "server_version"):
                if data.get(key) and not version:
                    version = _text(data.get(key))
            for key in ("kb_name", "knowledge_base_name", "name"):
                if data.get(key):
                    kb_name = _text(data.get(key))
                    break
        return version, kb_name

    def _kb_payload(self) -> dict[str, Any]:
        return {
            "kb_id": self.config.kb_id,
            "kb_name": "",
        }

    def _probe_kb_name(self, client: httpx.Client) -> str:
        try:
            kb_list_path = self.config.kb_list_path or DEFAULT_KB_LIST_PATH
            response = client.get(_url(self.config.base_url, kb_list_path), headers=self._headers())
            if response.status_code == 200:
                return self._extract_kb_name(response)
        except Exception:
            pass
        return ""

    def _extract_kb_name(self, response: httpx.Response) -> str:
        try:
            body = response.json()
        except Exception:
            return ""
        items = _extract_list(body)
        kb_id = self.config.kb_id
        for item in items:
            if not isinstance(item, dict):
                continue
            item_id = _text(item.get("id") or item.get("kb_id") or item.get("knowledge_base_id"))
            if not kb_id or item_id == kb_id:
                for key in ("name", "kb_name", "title"):
                    if item.get(key):
                        return _text(item.get(key))
        return ""

    def test_connection(self) -> dict[str, Any]:
        result = self.health()
        if result.get("ok") and self.config.kb_id:
            # 知识库范围探测：列表可读时确认目标 KB 存在（列表不可读时不臆断失败）
            try:
                with self._client() as client:
                    kb_list_path = self.config.kb_list_path or DEFAULT_KB_LIST_PATH
                    response = client.get(_url(self.config.base_url, kb_list_path), headers=self._headers())
                    if response.status_code == 200:
                        items = _extract_list(response.json())
                        ids = {
                            _text(item.get("id") or item.get("kb_id") or item.get("knowledge_base_id"))
                            for item in items if isinstance(item, dict)
                        }
                        if ids and self.config.kb_id not in ids:
                            result.update({
                                "ok": False,
                                "message": f"目标知识库 {self.config.kb_id} 不在当前账号可见的知识库列表中",
                                "kb_missing": True,
                            })
            except Exception:
                pass
        result["last_test_status"] = "ok" if result.get("ok") else "failed"
        result["last_test_message"] = result.get("message", "")
        result["checked_at"] = utcnow().isoformat()
        result["base_url_masked"] = mask_base_url(self.config.base_url)
        result["kb_id"] = self.config.kb_id
        result["mode"] = "rest"
        result["mock"] = False
        return result

    def _upload_paths(self) -> list[str]:
        kb = self.config.kb_id
        if self.config.upload_path:
            return [self.config.upload_path.format(kb_id=kb)]
        return [
            DEFAULT_UPLOAD_PATH.format(kb_id=kb),
            f"/api/v1/knowledge-bases/{kb}/knowledge/upload",
            f"/api/v1/knowledge-bases/{kb}/knowledge",
        ]

    def _delete_paths(self, doc_id: str) -> list[str]:
        kb = self.config.kb_id
        if self.config.delete_path:
            return [self.config.delete_path.format(kb_id=kb, doc_id=doc_id)]
        return [
            DEFAULT_DELETE_PATH.format(kb_id=kb, doc_id=doc_id),
            f"/api/v1/knowledge/{doc_id}",
        ]

    def sync_asset(self, asset, chunks=None) -> dict[str, Any]:
        if not self.config.active:
            return {"ok": False, "doc_id": "", "kb_id": self.config.kb_id, "message": "WeKnora 未启用", "degraded": True}
        if not self.config.kb_id:
            return {"ok": False, "doc_id": "", "kb_id": "", "message": "WeKnora 未配置 kb_id，无法同步", "degraded": True}
        try:
            data = get_storage().read_bytes(asset.object_uri)
        except Exception as exc:
            return {"ok": False, "doc_id": "", "kb_id": self.config.kb_id, "message": f"原件不可读取，无法同步：{type(exc).__name__}"}
        filename = asset.original_filename or f"{asset.asset_key}-v{asset.version_no}.md"
        metadata = {
            "title": asset.title,
            "asset_id": asset.id,
            "asset_key": asset.asset_key,
            "version_no": asset.version_no,
            "asset_type": asset.asset_type,
            "classification": asset.classification,
            "product_id": asset.product_id,
            "content_hash": asset.content_hash,
            "source": "xiaosu-ai-workbench",
        }
        last_error = "WeKnora 同步失败"
        auth_failed = False
        with self._client() as client:
            for path in self._upload_paths():
                try:
                    response = client.post(
                        _url(self.config.base_url, path),
                        headers=self._headers(),
                        files={"file": (filename, data, asset.mime or "application/octet-stream")},
                        data={"metadata": json.dumps(metadata, ensure_ascii=False)},
                    )
                except Exception as exc:
                    last_error = f"WeKnora 不可达：{type(exc).__name__}"
                    continue
                if response.status_code in (401, 403):
                    auth_failed = True
                    last_error = "WeKnora 认证失败，请检查服务端 API Key"
                    break
                if response.status_code in (404, 405):
                    last_error = f"WeKnora 同步端点不可用（HTTP {response.status_code}）"
                    continue
                if response.status_code >= 400:
                    detail = _safe_error_text(response)
                    last_error = f"WeKnora 同步失败（HTTP {response.status_code}）" + (f"：{detail}" if detail else "")
                    if response.status_code in (400, 422):
                        continue
                    break
                try:
                    body = response.json()
                except Exception:
                    body = {}
                doc_id = _extract_doc_id(body)
                if not doc_id:
                    last_error = "WeKnora 同步响应未返回可追溯的文档 ID"
                    continue
                return {
                    "ok": True,
                    "doc_id": doc_id,
                    "kb_id": self.config.kb_id,
                    "indexed_at": utcnow(),
                    "message": "WeKnora 同步成功",
                    "degraded": False,
                }
        return {
            "ok": False, "doc_id": "", "kb_id": self.config.kb_id, "message": last_error,
            "degraded": True, "auth_failed": auth_failed,
        }

    def delete_asset(self, doc_id: str) -> dict[str, Any]:
        if not self.config.active:
            return {"ok": False, "message": "WeKnora 未启用", "degraded": True}
        if not doc_id:
            return {"ok": False, "message": "缺少 WeKnora 文档 ID"}
        last_error = "WeKnora 映射移除失败"
        with self._client() as client:
            for path in self._delete_paths(doc_id):
                try:
                    response = client.delete(_url(self.config.base_url, path), headers=self._headers())
                except Exception as exc:
                    last_error = f"WeKnora 不可达：{type(exc).__name__}"
                    continue
                if response.status_code in (200, 202, 204, 404):
                    return {"ok": True, "message": "WeKnora 索引映射已移除（或本不存在）", "degraded": False}
                if response.status_code in (401, 403):
                    return {"ok": False, "message": "WeKnora 认证失败，无法移除索引映射", "degraded": True}
                last_error = f"WeKnora 映射移除失败（HTTP {response.status_code}）"
        return {"ok": False, "message": last_error, "degraded": True}

    def search(self, query: str, top_k: int = 5, filters: dict[str, Any] | None = None) -> dict[str, Any]:
        if not self.config.active:
            return {"ok": False, "items": [], "message": "WeKnora 未启用", "degraded": True}
        if not self.config.kb_id:
            return {"ok": False, "items": [], "message": "WeKnora 未配置 kb_id", "degraded": True}
        if self.config.search_path:
            search_paths = [self.config.search_path]
        else:
            search_paths = [DEFAULT_SEARCH_PATH, "/api/v1/knowledge/search", "/api/v1/search"]
        payload: dict[str, Any] = {
            "query": query,
            "knowledge_base_ids": [self.config.kb_id],
            "top_k": max(1, int(top_k)),
        }
        # 允许部署通过 config_json.search_extra 传入实例特有的检索参数
        extra = self.config.extra.get("search_extra") if isinstance(self.config.extra, dict) else None
        if isinstance(extra, dict):
            payload.update(extra)
        response: httpx.Response | None = None
        last_error = "WeKnora 检索不可达"
        with self._client() as client:
            for path in search_paths:
                try:
                    candidate = client.post(_url(self.config.base_url, path), headers=self._headers(), json=payload)
                except Exception as exc:
                    last_error = f"WeKnora 检索不可达：{type(exc).__name__}"
                    continue
                if candidate.status_code in (404, 405):
                    last_error = f"WeKnora 检索端点不可用（HTTP {candidate.status_code}）"
                    continue
                response = candidate
                break
        if response is None:
            return {"ok": False, "items": [], "message": last_error, "degraded": True}
        if response.status_code in (401, 403):
            return {"ok": False, "items": [], "message": "WeKnora 检索认证失败，请检查服务端 API Key", "degraded": True}
        if response.status_code >= 400:
            detail = _safe_error_text(response)
            return {
                "ok": False, "items": [], "degraded": True,
                "message": f"WeKnora 检索失败（HTTP {response.status_code}）" + (f"：{detail}" if detail else ""),
            }
        try:
            body = response.json()
        except Exception:
            return {"ok": False, "items": [], "message": "WeKnora 检索响应不是有效 JSON", "degraded": True}
        if isinstance(body, dict) and body.get("success") is False:
            return {"ok": False, "items": [], "message": f"WeKnora 检索失败：{_text(body.get('message') or body.get('error'))[:200]}", "degraded": True}
        raw_items = _extract_list(body)
        items: list[dict[str, Any]] = []
        for raw in raw_items:
            if not isinstance(raw, dict):
                continue
            text = _text(
                raw.get("content") or raw.get("chunk_content") or raw.get("text") or raw.get("snippet") or raw.get("chunk")
            )
            if not text:
                continue
            doc_id = _text(
                raw.get("knowledge_id") or raw.get("doc_id") or raw.get("document_id") or raw.get("file_id")
            )
            if not doc_id and isinstance(raw.get("knowledge"), dict):
                doc_id = _text(raw["knowledge"].get("id") or raw["knowledge"].get("knowledge_id"))
                if not doc_id:
                    doc_id = _text(raw["knowledge"].get("doc_id"))
            score = 0.0
            for key in ("score", "similarity", "rerank_score", "relevance_score"):
                if raw.get(key) is not None:
                    try:
                        score = float(raw[key])
                        break
                    except (TypeError, ValueError):
                        continue
            locator = _text(raw.get("locator") or raw.get("chunk_locator"))
            title = _text(raw.get("title") or raw.get("knowledge_title"))
            items.append({"doc_id": doc_id, "text": text, "score": score, "locator": locator, "title": title})
        return {"ok": True, "items": items, "total": len(items), "message": "", "degraded": False, "mock": False}


def get_adapter(db: Session | None = None, tenant_id: str = "tenant_demo") -> WeKnoraAdapter:
    """按当前配置返回适配器：Mock / REST / 未配置。"""
    config = load_config(db, tenant_id)
    if config.mock and config.enabled:
        return MockWeKnoraAdapter(config)
    if config.base_url and config.enabled:
        return RestWeKnoraAdapter(config)
    return UnconfiguredAdapter(config)


def connection_info(config: WeKnoraConfig | None = None) -> dict[str, Any]:
    """概览用连接信息：只含掩码，不含任何密钥。"""
    cfg = config or load_config(None)
    configured = cfg.configured
    enabled = cfg.enabled
    available = configured and enabled
    if cfg.mock and enabled:
        status = "mock"
        message = "WeKnora Mock 模式：已启用离线契约适配器，未访问真实实例"
    elif not configured:
        status = "not_configured"
        message = "WeKnora 未配置：使用本地已发布证据检索，显式降级"
    elif not enabled:
        status = "disabled"
        message = "WeKnora 连接已禁用：使用本地已发布证据检索，显式降级"
    elif cfg.last_test_status in {"ok", "success"}:
        status = "ok"
        message = cfg.last_test_message or "WeKnora 连接正常"
    elif cfg.last_test_status in {"failed", "error"}:
        status = "failed"
        message = cfg.last_test_message or "WeKnora 连接测试失败"
    else:
        status = "configured"
        message = "WeKnora 已配置，尚未测试连接；检索时将实时探测并在失败时降级"
    return {
        "configured": configured,
        "enabled": enabled,
        "available": available,
        "status": status,
        "message": message,
        "base_url_masked": mask_base_url(cfg.base_url),
        "kb_id": cfg.kb_id,
        "last_test_status": cfg.last_test_status or "unknown",
        "last_test_message": cfg.last_test_message or "",
        "mode": cfg.mode,
        "mock": bool(cfg.mock),
        "source": cfg.source,
        "degraded": not available,
    }


def test_connection(
    db: Session | None = None,
    tenant_id: str = "tenant_demo",
    *,
    base_url: str | None = None,
    api_key: str | None = None,
    kb_id: str | None = None,
    timeout_s: float | None = None,
    mock: bool | None = None,
    enabled: bool | None = None,
) -> dict[str, Any]:
    """连接测试助手（治理接口与健康检查可复用）；不修改数据库、不抛网络异常。

    支持显式覆盖运行时参数（治理接口可能传入尚未保存的配置）；未传或为空时回退到
    ConnectorConfig / 环境变量。mock 仅接受显式 True，避免调用方传 False 时覆盖连接器
    已保存的 Mock 开关。任何情况下都不回显 API Key。
    """
    config = load_config(db, tenant_id)
    if base_url:
        config.base_url = _text(base_url)
    if api_key:
        config.api_key = _text(api_key)
    if kb_id:
        config.kb_id = _text(kb_id)
    if timeout_s is not None:
        try:
            config.timeout_s = max(0.5, min(120.0, float(timeout_s)))
        except (TypeError, ValueError):
            pass
    if mock:
        config.mock = True
    if enabled is not None:
        config.enabled = bool(enabled)
    if config.mock and config.enabled:
        adapter: WeKnoraAdapter = MockWeKnoraAdapter(config)
    elif config.base_url and config.enabled:
        adapter = RestWeKnoraAdapter(config)
    else:
        adapter = UnconfiguredAdapter(config)
    try:
        result = adapter.test_connection()
    except Exception as exc:  # 防御性兜底：绝不泄露异常细节中的潜在凭据
        result = {
            "ok": False,
            "reachable": False,
            "authenticated": False,
            "version": "",
            "kb_name": "",
            "message": f"WeKnora 连接测试异常：{type(exc).__name__}",
            "degraded": True,
            "mode": adapter.config.mode,
            "mock": bool(adapter.config.mock),
            "last_test_status": "failed",
            "last_test_message": "连接测试异常",
            "checked_at": datetime.utcnow().isoformat(),
            "base_url_masked": mask_base_url(adapter.config.base_url),
            "kb_id": adapter.config.kb_id,
        }
    result.setdefault("mode", adapter.config.mode)
    result.setdefault("mock", bool(adapter.config.mock))
    result.setdefault("base_url_masked", mask_base_url(adapter.config.base_url))
    result.setdefault("kb_id", adapter.config.kb_id)
    return result


# 供其他模块按约定名称调用
__all__ = [
    "WeKnoraConfig",
    "WeKnoraAdapter",
    "MockWeKnoraAdapter",
    "RestWeKnoraAdapter",
    "UnconfiguredAdapter",
    "get_adapter",
    "load_config",
    "connection_info",
    "test_connection",
    "mask_base_url",
]
