/**
 * 小塑 AI 工作台 Client 插件 — 构建产物。
 * 源码：plugins/xiaosu-workbench/client/src/；由 scripts/build-client.mjs 生成。
 * 仅依赖 DSH 浏览器模块表提供的 react；不打包宿主 UI 组件。
 */
window.__ModuleLoader__.load({
  id: "@local/xiaosu-workbench",
  factory(require) {
    const module = { exports: {} };
    const exports = module.exports;
var __create = Object.create;
var __defProp = Object.defineProperty;
var __getOwnPropDesc = Object.getOwnPropertyDescriptor;
var __getOwnPropNames = Object.getOwnPropertyNames;
var __getProtoOf = Object.getPrototypeOf;
var __hasOwnProp = Object.prototype.hasOwnProperty;
var __export = (target, all) => {
  for (var name in all)
    __defProp(target, name, { get: all[name], enumerable: true });
};
var __copyProps = (to, from, except, desc) => {
  if (from && typeof from === "object" || typeof from === "function") {
    for (let key of __getOwnPropNames(from))
      if (!__hasOwnProp.call(to, key) && key !== except)
        __defProp(to, key, { get: () => from[key], enumerable: !(desc = __getOwnPropDesc(from, key)) || desc.enumerable });
  }
  return to;
};
var __toESM = (mod, isNodeMode, target) => (target = mod != null ? __create(__getProtoOf(mod)) : {}, __copyProps(
  // If the importer is in node compatibility mode or this is not an ESM
  // file that has been converted to a CommonJS file using a Babel-
  // compatible transform (i.e. "__esModule" has not been set), then set
  // "default" to the CommonJS "module.exports" for node compatibility.
  isNodeMode || !mod || !mod.__esModule ? __defProp(target, "default", { value: mod, enumerable: true }) : target,
  mod
));
var __toCommonJS = (mod) => __copyProps(__defProp({}, "__esModule", { value: true }), mod);

// plugins/xiaosu-workbench/client/src/main.jsx
var main_exports = {};
__export(main_exports, {
  apply: () => apply,
  default: () => main_default,
  inject: () => inject
});
module.exports = __toCommonJS(main_exports);
var import_react16 = __toESM(require("react"), 1);

// plugins/xiaosu-workbench/client/src/jsx.js
var import_react = __toESM(require("react"), 1);
var h = import_react.default.createElement;
var Fragment = import_react.default.Fragment;

// plugins/xiaosu-workbench/client/src/App.jsx
var import_react15 = __toESM(require("react"), 1);

// plugins/xiaosu-workbench/client/src/api.js
var API_BASE = "/xiaosu/api/v1";
var USER_KEY = "xiaosu.user";
var DEFAULT_USER = "user-admin";
function getUserId() {
  try {
    return window.localStorage.getItem(USER_KEY) || DEFAULT_USER;
  } catch (e) {
    return DEFAULT_USER;
  }
}
function setUserId(id) {
  try {
    if (id) window.localStorage.setItem(USER_KEY, id);
  } catch (e) {
  }
}
function genKey(prefix = "xs") {
  try {
    if (window.crypto && window.crypto.randomUUID) return `${prefix}-${window.crypto.randomUUID()}`;
  } catch (e) {
  }
  return `${prefix}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
}
function apiUrl(path) {
  if (!path) return "";
  const p = String(path);
  if (/^(https?:)?\/\//i.test(p) || p.startsWith("blob:") || p.startsWith("data:")) return p;
  if (p.startsWith("/xiaosu/")) return p;
  if (p.startsWith("/xiaosu")) return p;
  if (p.startsWith("/api/v1")) return `/xiaosu${p}`;
  if (p.startsWith("/")) return `${API_BASE}${p}`;
  return `${API_BASE}/${p}`;
}
var ApiError = class extends Error {
  constructor(problem, status, traceId) {
    const p = problem && typeof problem === "object" ? problem : {};
    const message = p.message || p.detail || p.title || `请求失败（HTTP ${status || "?"}）`;
    super(message);
    this.name = "ApiError";
    this.status = status || p.status || 0;
    this.code = p.code || "";
    this.title = p.title || "";
    this.detail = p.detail || "";
    this.errors = Array.isArray(p.errors) ? p.errors : [];
    this.traceId = traceId || p.trace_id || "";
    this.retryable = p.retryable !== void 0 ? !!p.retryable : this.status >= 500;
    this.problem = p;
    this.payload = p;
  }
};
function errorText(err) {
  if (!err) return "未知错误";
  if (err.name === "AbortError") return "请求超时，服务暂时没有响应，请稍后重试。";
  if (!(err instanceof ApiError)) {
    return err.message || "网络异常，无法连接小塑服务。";
  }
  let msg = err.message || "请求失败";
  const st = err.status;
  if (st === 401 && !/身份|登录|凭据/.test(msg)) msg = `身份校验失败：${msg}`;
  else if (st === 403 && !/权限/.test(msg)) msg = `无权限执行该操作：${msg}`;
  else if (st === 404 && !/不存在|未找到/.test(msg)) msg = `资源不存在或已删除：${msg}`;
  else if (st === 409 && !/冲突|已存在|重复|状态/.test(msg)) msg = `操作冲突：${msg}`;
  else if (st === 422 && !/校验|格式|无效/.test(msg)) msg = `请求校验失败：${msg}`;
  if (err.code && err.code !== "VALIDATION_ERROR" && !msg.includes(err.code)) {
    if (err.code === "DUPLICATE_USCC") msg = `统一社会信用代码已存在：${err.message}`;
    else if (err.code === "EXTERNAL_AUTHORIZATION_REQUIRED" || err.code === "AUTHORIZATION_REQUIRED") {
      msg = "该需求需要库外探索授权（R3），请先确认授权后重试。";
    } else if (err.code === "EXTERNAL_AUTHORIZATION_REQUIRED") msg = err.message;
  }
  return msg;
}
function errorMeta(err) {
  if (!err || !(err instanceof ApiError)) return "";
  const bits = [];
  if (err.code) bits.push(err.code);
  if (err.traceId) bits.push(`trace ${err.traceId}`);
  return bits.join(" · ");
}
function buildQuery(query) {
  if (!query) return "";
  const sp = new URLSearchParams();
  Object.keys(query).forEach((k) => {
    const v = query[k];
    if (v === void 0 || v === null || v === "") return;
    if (Array.isArray(v)) v.forEach((x) => x !== "" && x !== null && x !== void 0 && sp.append(k, x));
    else sp.append(k, String(v));
  });
  const s = sp.toString();
  return s ? `?${s}` : "";
}
async function parseBody(res) {
  const ct = (res.headers.get("content-type") || "").toLowerCase();
  if (ct.includes("application/json") || ct.includes("+json")) {
    try {
      return await res.json();
    } catch (e) {
      return null;
    }
  }
  const text = await res.text();
  return text;
}
function resolveTrace(res, body) {
  const h2 = res && res.headers ? res.headers.get("x-trace-id") : "";
  return body && body.trace_id || h2 || "";
}
async function rawRequest(method, path, opts = {}) {
  const {
    body,
    query,
    timeoutMs = 3e4,
    idempotency,
    headers: extraHeaders,
    signal,
    responseType
  } = opts;
  const url = apiUrl(path) + buildQuery(query);
  const headers = {
    Accept: "application/json",
    "X-Xiaosu-User": getUserId(),
    ...extraHeaders || {}
  };
  let payload;
  if (body instanceof FormData) {
    payload = body;
  } else if (body !== void 0 && body !== null) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }
  if (idempotency) headers["Idempotency-Key"] = idempotency;
  const ctrl = new AbortController();
  const timer = window.setTimeout(() => ctrl.abort(), timeoutMs);
  const onAbort = () => ctrl.abort();
  if (signal) {
    if (signal.aborted) ctrl.abort();
    else signal.addEventListener("abort", onAbort);
  }
  let res;
  try {
    res = await window.fetch(url, {
      method,
      headers,
      body: payload,
      credentials: "same-origin",
      signal: ctrl.signal
    });
  } catch (e) {
    window.clearTimeout(timer);
    if (signal) signal.removeEventListener("abort", onAbort);
    if (e && e.name === "AbortError") {
      const err2 = new Error("请求超时或被取消");
      err2.name = "AbortError";
      throw err2;
    }
    const err = new Error("无法连接小塑服务，请检查后端服务或网络。");
    err.network = true;
    throw err;
  }
  window.clearTimeout(timer);
  if (signal) signal.removeEventListener("abort", onAbort);
  if (responseType === "blob") {
    if (!res.ok) {
      let problem = null;
      try {
        problem = await res.json();
      } catch (e) {
        problem = null;
      }
      throw new ApiError(problem || { message: `下载失败（HTTP ${res.status}）` }, res.status, resolveTrace(res, problem));
    }
    return { blob: await res.blob(), response: res };
  }
  const data = await parseBody(res);
  if (!res.ok) {
    let problem = data;
    if (!problem || typeof problem !== "object") problem = { message: typeof data === "string" && data ? data.slice(0, 300) : `请求失败（HTTP ${res.status}）` };
    throw new ApiError(problem, res.status, resolveTrace(res, problem));
  }
  return data === null || data === void 0 ? {} : data;
}
function get(path, query, opts = {}) {
  return rawRequest("GET", path, { ...opts, query });
}
function post(path, body, opts = {}) {
  return rawRequest("POST", path, { ...opts, body: body === void 0 ? {} : body });
}
function put(path, body, opts = {}) {
  return rawRequest("PUT", path, { ...opts, body: body === void 0 ? {} : body });
}
function patch(path, body, opts = {}) {
  return rawRequest("PATCH", path, { ...opts, body: body === void 0 ? {} : body });
}
function del(path, body, opts = {}) {
  return rawRequest("DELETE", path, { ...opts, body });
}
function uploadWithProgress(path, formData, opts = {}) {
  const { onProgress, idempotency, timeoutMs = 12e4, method = "POST", signal } = opts;
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    const headers = { Accept: "application/json", "X-Xiaosu-User": getUserId() };
    if (idempotency) headers["Idempotency-Key"] = idempotency;
    xhr.open(method, apiUrl(path), true);
    Object.keys(headers).forEach((k) => xhr.setRequestHeader(k, headers[k]));
    xhr.timeout = timeoutMs;
    xhr.upload.onprogress = (ev) => {
      if (ev.lengthComputable && onProgress) onProgress(Math.min(100, Math.round(ev.loaded / ev.total * 100)));
    };
    xhr.onload = () => {
      let data = null;
      const ct = (xhr.getResponseHeader("content-type") || "").toLowerCase();
      if (ct.includes("json")) {
        try {
          data = JSON.parse(xhr.responseText);
        } catch (e) {
          data = null;
        }
      } else {
        data = xhr.responseText;
      }
      if (xhr.status >= 200 && xhr.status < 300) {
        if (onProgress) onProgress(100);
        resolve(data || {});
      } else {
        let problem = data;
        if (!problem || typeof problem !== "object") {
          problem = { message: typeof data === "string" && data ? data.slice(0, 300) : `上传失败（HTTP ${xhr.status}）` };
        }
        reject(new ApiError(problem, xhr.status, xhr.getResponseHeader("x-trace-id") || problem && problem.trace_id || ""));
      }
    };
    xhr.onerror = () => {
      const err = new Error("网络异常，上传失败。");
      err.network = true;
      reject(err);
    };
    xhr.ontimeout = () => {
      const err = new Error("上传超时，请重试。");
      err.name = "AbortError";
      reject(err);
    };
    xhr.onabort = () => {
      const err = new Error("上传已取消。");
      err.name = "AbortError";
      reject(err);
    };
    if (signal) {
      if (signal.aborted) {
        xhr.abort();
        return;
      }
      signal.addEventListener("abort", () => xhr.abort());
    }
    xhr.send(formData);
  });
}
function downloadBlob(path, query) {
  return rawRequest("GET", path, { query, responseType: "blob", timeoutMs: 12e4 });
}
function saveBlob(blob, filename) {
  try {
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename || "download";
    a.rel = "noopener";
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.setTimeout(() => window.URL.revokeObjectURL(url), 1500);
  } catch (e) {
  }
}
async function checkHealth() {
  const candidates = ["/xiaosu/health", "/xiaosu/ready"];
  let lastErr = null;
  for (let i = 0; i < candidates.length; i += 1) {
    try {
      const res = await window.fetch(candidates[i], {
        method: "GET",
        headers: { Accept: "application/json", "X-Xiaosu-User": getUserId() },
        credentials: "same-origin",
        cache: "no-store"
      });
      const ct = (res.headers.get("content-type") || "").toLowerCase();
      if (res.status === 404 || !ct.includes("json")) continue;
      let data = null;
      try {
        data = await res.json();
      } catch (e) {
        data = null;
      }
      if (data && (data.status || data.service || data.version)) {
        return { ok: res.ok && data.status !== "degraded" ? true : res.ok, data, url: candidates[i], degraded: data.status === "degraded" };
      }
    } catch (e) {
      lastErr = e;
    }
  }
  return { ok: false, error: lastErr, data: null };
}
function formDataOf(fields, files, fileField = "file") {
  const fd = new FormData();
  Object.keys(fields || {}).forEach((k) => {
    const v = fields[k];
    if (v === void 0 || v === null || v === "") return;
    if (Array.isArray(v)) v.forEach((x) => fd.append(k, x));
    else fd.append(k, String(v));
  });
  if (files) {
    if (Array.isArray(files)) files.forEach((f) => fd.append(fileField, f, f.name || "file"));
    else fd.append(fileField, files, files.name || "file");
  }
  return fd;
}
var api = {
  // 会话 / 首页 / 助手
  health: checkHealth,
  me: () => get("/me"),
  demoUsers: () => get("/demo/users"),
  demoSwitch: (userId) => post("/demo/switch", { user_id: userId, userId }),
  dashboard: () => get("/dashboard"),
  assistantQuery: (query, extra) => post("/assistant/query", { query, ...extra || {} }, { timeoutMs: 6e4 }),
  notifications: (query) => get("/notifications", query),
  readNotification: (id) => post(`/notifications/${encodeURIComponent(id)}/read`, {}),
  // 客户
  customers: (query) => get("/customers", query),
  customer: (id) => get(`/customers/${encodeURIComponent(id)}`),
  createCustomer: (body, idem) => post("/customers", body, { idempotency: idem }),
  updateCustomer: (id, body) => patch(`/customers/${encodeURIComponent(id)}`, body),
  archiveCustomer: (id, body) => post(`/customers/${encodeURIComponent(id)}/archive`, body),
  mergeCustomer: (id, body) => post(`/customers/${encodeURIComponent(id)}/merge`, body),
  transferCustomer: (id, body) => post(`/customers/${encodeURIComponent(id)}/transfer`, body),
  addContact: (id, body) => post(`/customers/${encodeURIComponent(id)}/contacts`, body),
  updateContact: (id, body) => patch(`/contacts/${encodeURIComponent(id)}`, body),
  addFollowup: (id, body) => post(`/customers/${encodeURIComponent(id)}/follow-ups`, body),
  updateFollowup: (id, body) => patch(`/follow-ups/${encodeURIComponent(id)}`, body),
  customerRequirements: (id) => get(`/customers/${encodeURIComponent(id)}/requirements`),
  customerDraft: (fields, files, onProgress) => {
    const fd = formDataOf(fields, files, "files");
    return uploadWithProgress("/assistant/customer-drafts", fd, { onProgress, timeoutMs: 9e4 });
  },
  // 需求
  requirements: (query) => get("/requirements", query),
  createRequirement: (body, idem) => post("/requirements", body, { idempotency: idem }),
  requirement: (id) => get(`/requirements/${encodeURIComponent(id)}`),
  uploadAttachment: (id, file, onProgress, idem) => {
    const fd = new FormData();
    fd.append("file", file, file.name || "file");
    return uploadWithProgress(`/requirements/${encodeURIComponent(id)}/attachments`, fd, { onProgress, idempotency: idem, timeoutMs: 12e4 });
  },
  analyzeRequirement: (id, body) => post(`/requirements/${encodeURIComponent(id)}/analyze`, body || {}),
  answerDialogues: (id, body, idem) => post(`/requirements/${encodeURIComponent(id)}/dialogues`, body, { idempotency: idem }),
  validateFields: (id, body) => post(`/requirements/${encodeURIComponent(id)}/field-validate`, body || {}),
  baselines: (id) => get(`/requirements/${encodeURIComponent(id)}/baselines`),
  confirmBaseline: (id, body, idem) => post(`/requirements/${encodeURIComponent(id)}/baselines`, body, { idempotency: idem }),
  generateScheme: (id, body, idem) => post(`/requirements/${encodeURIComponent(id)}/schemes`, body, { idempotency: idem, timeoutMs: 18e4 }),
  requirementVersions: (id) => get(`/requirements/${encodeURIComponent(id)}/versions`),
  runMatches: (id, body) => post(`/requirements/${encodeURIComponent(id)}/matches`, body || {}),
  imageSearch: (file) => {
    const fd = new FormData();
    fd.append("file", file, file.name || "image");
    return uploadWithProgress("/products/image-search", fd, { timeoutMs: 9e4 });
  },
  // 方案 / 报告 / 反馈
  scheme: (id) => get(`/schemes/${encodeURIComponent(id)}`),
  g1: (id, body) => post(`/schemes/${encodeURIComponent(id)}/g1`, body),
  g2: (id, body) => post(`/schemes/${encodeURIComponent(id)}/g2`, body),
  feedback: (id, body, idem) => post(`/schemes/${encodeURIComponent(id)}/feedback`, body, { idempotency: idem, timeoutMs: 12e4 }),
  annotation: (id, body) => post(`/schemes/${encodeURIComponent(id)}/annotations`, body),
  evidence: (url) => get(url),
  // 知识库
  knowledgeOverview: () => get("/knowledge/overview"),
  knowledgeAssets: (query) => get("/knowledge/assets", query),
  knowledgeAsset: (id) => get(`/knowledge/assets/${encodeURIComponent(id)}`),
  knowledgeAction: (id, action, body) => post(`/knowledge/assets/${encodeURIComponent(id)}/${action}`, body || {}),
  uploadKnowledgeAsset: (fields, file, onProgress, idem) => {
    const fd = formDataOf(fields, file, "file");
    return uploadWithProgress("/knowledge/assets", fd, { onProgress, idempotency: idem, timeoutMs: 18e4 });
  },
  knowledgeSearch: (query) => get("/knowledge/search", query),
  knowledgeEval: () => get("/knowledge/eval"),
  knowledgeEvalRun: () => post("/knowledge/eval/run", {}, { timeoutMs: 18e4 }),
  // 基础资料
  mdList: (resource, query) => get(`/${resource}`, query),
  mdItem: (resource, id) => get(`/${resource}/${encodeURIComponent(id)}`),
  datasheets: () => get("/datasheets"),
  datasheet: (productId) => get(`/datasheets/${encodeURIComponent(productId)}`),
  mdCreate: (resource, body) => post(`/${resource}`, body, { idempotency: genKey("md") }),
  mdUpdate: (resource, id, body) => patch(`/${resource}/${encodeURIComponent(id)}`, body),
  mdAction: (resource, id, action, body) => post(`/${resource}/${encodeURIComponent(id)}/${action}`, body || {}),
  productImageUrl: (id) => apiUrl(`/api/v1/products/${encodeURIComponent(id)}/image`),
  imageSearchForProduct: (file) => {
    const fd = new FormData();
    fd.append("file", file, file.name || "image");
    return uploadWithProgress("/products/image-search", fd, { timeoutMs: 9e4 });
  },
  // 导入
  importTemplate: (kind, format) => downloadBlob(`/imports/template/${encodeURIComponent(kind)}`, { format }),
  importPrecheck: (kind, file, onProgress) => {
    const fd = new FormData();
    fd.append("kind", kind);
    fd.append("file", file, file.name || "file");
    return uploadWithProgress("/imports/precheck", fd, { onProgress, timeoutMs: 12e4 });
  },
  importCommit: (id, body) => post(`/imports/${encodeURIComponent(id)}/commit`, body, { timeoutMs: 12e4 }),
  imports: (query) => get("/imports", query),
  importJob: (id) => get(`/imports/${encodeURIComponent(id)}`),
  importAction: (id, action) => post(`/imports/${encodeURIComponent(id)}/${action}`, {}),
  importRows: (id, query) => get(`/imports/${encodeURIComponent(id)}/rows`, query),
  importReceipt: (id, type) => downloadBlob(`/imports/${encodeURIComponent(id)}/receipt`, { type }),
  // 治理 / 配置
  config: () => get("/config"),
  saveConfig: (body, idem) => put("/config", body, { idempotency: idem }),
  testConnector: (body) => post("/config/connectors/test", body || {}, { timeoutMs: 45e3 }),
  users: (query) => get("/users", query),
  createUser: (body) => post("/users", body, { idempotency: genKey("user") }),
  updateUser: (id, body) => patch(`/users/${encodeURIComponent(id)}`, body),
  schedules: (query) => get("/schedules", query),
  createSchedule: (body) => post("/schedules", body, { idempotency: genKey("schedule") }),
  updateSchedule: (id, body) => patch(`/schedules/${encodeURIComponent(id)}`, body),
  runSchedule: (id) => post(`/schedules/${encodeURIComponent(id)}/run`, {}, { timeoutMs: 12e4 }),
  tasks: (query) => get("/tasks", query),
  retryTask: (id) => post(`/tasks/${encodeURIComponent(id)}/retry`, {}, { timeoutMs: 6e4 }),
  audit: (query) => get("/audit", query),
  auditExport: (query) => downloadBlob("/audit/export", query),
  memories: (query) => get("/memories", query),
  confirmMemory: (id, body) => post(`/memories/${encodeURIComponent(id)}/confirm`, body || {}),
  deleteMemory: (id) => del(`/memories/${encodeURIComponent(id)}`),
  // 通用
  get,
  post,
  put,
  patch,
  del,
  uploadRaw: uploadWithProgress
};

// plugins/xiaosu-workbench/client/src/icons.jsx
var PATHS = {
  home: ["M3 10.8 12 3.5l9 7.3", "M5.2 9.4V20.5h13.6V9.4", "M9.6 20.5v-6.2h4.8v6.2"],
  users: ["M16 20v-1.8a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4V20", "M9 3.6a3.7 3.7 0 1 1 0 7.4 3.7 3.7 0 0 1 0-7.4Z", "M22 20v-1.8a4 4 0 0 0-3-3.87", "M16 3.8a3.7 3.7 0 0 1 0 7.2"],
  file: ["M14 3H6.5A1.5 1.5 0 0 0 5 4.5v15A1.5 1.5 0 0 0 6.5 21h11a1.5 1.5 0 0 0 1.5-1.5V8l-5-5Z", "M14 3v5h5", "M8.5 12.5h7", "M8.5 16h5"],
  book: ["M4 5.5A2.5 2.5 0 0 1 6.5 3H20v15.5H6.5A2.5 2.5 0 0 0 4 21V5.5Z", "M4 18.5A2.5 2.5 0 0 1 6.5 16H20", "M8.5 7.5h7"],
  database: ["M12 3c4.4 0 8 1.3 8 3s-3.6 3-8 3-8-1.3-8-3 3.6-3 8-3Z", "M4 6v6c0 1.7 3.6 3 8 3s8-1.3 8-3V6", "M4 12v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6"],
  settings: ["M12 15.2a3.2 3.2 0 1 0 0-6.4 3.2 3.2 0 0 0 0 6.4Z", "M19.4 15a1.7 1.7 0 0 0 .34 1.87l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.7 1.7 0 0 0-1.87-.34 1.7 1.7 0 0 0-1 1.55V21a2 2 0 1 1-4 0v-.09a1.7 1.7 0 0 0-1.1-1.55 1.7 1.7 0 0 0-1.87.34l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.7 1.7 0 0 0 .34-1.87 1.7 1.7 0 0 0-1.55-1H3a2 2 0 1 1 0-4h.09a1.7 1.7 0 0 0 1.55-1.1 1.7 1.7 0 0 0-.34-1.87l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.7 1.7 0 0 0 1.87.34h.08a1.7 1.7 0 0 0 1-1.55V3a2 2 0 1 1 4 0v.09a1.7 1.7 0 0 0 1 1.55 1.7 1.7 0 0 0 1.87-.34l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.7 1.7 0 0 0-.34 1.87v.08a1.7 1.7 0 0 0 1.55 1H21a2 2 0 1 1 0 4h-.09a1.7 1.7 0 0 0-1.51 1Z"],
  search: ["M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14Z", "m20 20-4.2-4.2"],
  bell: ["M18 8.5a6 6 0 1 0-12 0c0 7-2.5 8-2.5 8h17S18 15.5 18 8.5Z", "M13.7 20a2 2 0 0 1-3.4 0"],
  help: ["M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Z", "M9.1 9a3 3 0 0 1 5.8 1c0 2-3 2.6-3 4.2", "M12 17.6h.01"],
  bot: ["M12 8.2V5", "M9 5h6", "M6 8.2h12a2 2 0 0 1 2 2V17a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V10.2a2 2 0 0 1 2-2Z", "M9.2 12.6h.01", "M14.8 12.6h.01", "M9.3 15.6c1.6 1.1 3.8 1.1 5.4 0"],
  plus: ["M12 5v14", "M5 12h14"],
  close: ["m6 6 12 12", "M18 6 6 18"],
  check: ["m5 12.5 4.5 4.5L19 7.5"],
  chevronDown: ["m6 9 6 6 6-6"],
  chevronUp: ["m6 15 6-6 6 6"],
  chevronRight: ["m9 6 6 6-6 6"],
  chevronLeft: ["m15 6-6 6 6 6"],
  arrowLeft: ["M20 12H4", "m10 6-6 6 6 6"],
  arrowRight: ["M4 12h16", "m14 6 6 6-6 6"],
  download: ["M12 3v12", "m7 10 5 5 5-5", "M4 20h16"],
  upload: ["M12 16V4", "m7 9 5-5 5 5", "M4 20h16"],
  external: ["M14 4h6v6", "M20 4 10.5 13.5", "M18 14v4.5a1.5 1.5 0 0 1-1.5 1.5h-11A1.5 1.5 0 0 1 4 18.5v-11A1.5 1.5 0 0 1 5.5 6H10"],
  refresh: ["M20 11a8 8 0 1 0-2.3 6.2", "M20 4.5V11h-6.2"],
  trash: ["M4 7h16", "M9.5 7V4.5h5V7", "M6.5 7l.8 12.2A1.5 1.5 0 0 0 8.8 20.5h6.4a1.5 1.5 0 0 0 1.5-1.3L17.5 7", "M10 11v5.5", "M14 11v5.5"],
  edit: ["M4 20h4.2L19.5 8.7a2.1 2.1 0 0 0 0-3L18.3 4.5a2.1 2.1 0 0 0-3 0L4 15.8V20Z", "m14.2 5.6 4.2 4.2"],
  filter: ["M3.5 5.5h17", "M6.5 12h11", "M10 18.5h4"],
  clock: ["M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Z", "M12 7v5.2l3.4 2"],
  alert: ["M12 3.2 2.8 19.5h18.4L12 3.2Z", "M12 9.5v4.3", "M12 16.8h.01"],
  info: ["M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Z", "M12 11v5.5", "M12 7.5h.01"],
  checkCircle: ["M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Z", "m8 12.3 2.8 2.8L16.3 9.5"],
  xCircle: ["M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Z", "m9 9 6 6", "m15 9-6 6"],
  lock: ["M6.5 10.5h11a1.5 1.5 0 0 1 1.5 1.5v7a1.5 1.5 0 0 1-1.5 1.5h-11A1.5 1.5 0 0 1 5 19v-7a1.5 1.5 0 0 1 1.5-1.5Z", "M8 10.5V7.8a4 4 0 0 1 8 0v2.7"],
  send: ["M21 3 10.5 13.5", "M21 3 14.5 21l-4-7.5L3 9.5 21 3Z"],
  paperclip: ["M20.5 11.5 12.4 19.6a5 5 0 0 1-7.1-7.1l8.3-8.3a3.3 3.3 0 0 1 4.7 4.7l-8.2 8.2a1.7 1.7 0 0 1-2.4-2.4l7.6-7.6"],
  user: ["M19 20.5v-1.8a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v1.8", "M12 3.6a3.7 3.7 0 1 1 0 7.4 3.7 3.7 0 0 1 0-7.4Z"],
  logout: ["M9.5 20.5H5.5A1.5 1.5 0 0 1 4 19V5a1.5 1.5 0 0 1 1.5-1.5h4", "M16 16.5 20.5 12 16 7.5", "M20.5 12H9.5"],
  more: ["M5 12h.01", "M12 12h.01", "M19 12h.01"],
  archive: ["M3.5 4.5h17v4h-17z", "M5 8.5V20h14V8.5", "M9.5 12.5h5"],
  merge: ["M7 3.5v5.2c0 2.5 2 4.5 4.5 4.5H17", "M13.5 9.5 17 13l-3.5 3.5", "M7 20.5v-5.6", "M4 17.5h6"],
  transfer: ["M4 8h15", "m15 4 4 4-4 4", "M20 16H5", "m9 12-4 4 4 4"],
  eye: ["M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12Z", "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z"],
  play: ["m7 4.5 12 7.5-12 7.5v-15Z"],
  pause: ["M8 4.5v15", "M16 4.5v15"],
  stop: ["M6 6h12v12H6z"],
  copy: ["M9 9h10.5v11.5H9z", "M15 9V4.5H4.5V15H9"],
  star: ["m12 3.2 2.7 5.6 6.1.9-4.4 4.3 1 6.1-5.4-2.9-5.4 2.9 1-6.1L3.2 9.7l6.1-.9L12 3.2Z"],
  layers: ["m12 3 9 4.8-9 4.8-9-4.8L12 3Z", "m3 12 9 4.8 9-4.8", "m3 16.4 9 4.8 9-4.8"],
  message: ["M20.5 12a8.5 8.5 0 0 1-12.3 7.6L3.5 20.5l1-4.4A8.5 8.5 0 1 1 20.5 12Z"],
  shield: ["M12 3 4.5 6v5.6c0 4.6 3.1 8.2 7.5 9.9 4.4-1.7 7.5-5.3 7.5-9.9V6L12 3Z", "m9 12 2.2 2.2L15.2 10"],
  bolt: ["m13 2.5-8 11h6l-1 8 8-11h-6l1-8Z"],
  calendar: ["M5 5.5h14A1.5 1.5 0 0 1 20.5 7v12a1.5 1.5 0 0 1-1.5 1.5H5A1.5 1.5 0 0 1 3.5 19V7A1.5 1.5 0 0 1 5 5.5Z", "M3.5 10h17", "M8 3v4", "M16 3v4"],
  tag: ["M20 12.5 12.5 20a1.7 1.7 0 0 1-2.4 0L3.5 13.4V4h9.4l7.1 6.1a1.7 1.7 0 0 1 0 2.4Z", "M7.5 7.5h.01"],
  link: ["M10 14a4 4 0 0 0 5.7 0l3-3A4 4 0 0 0 13 5.3l-1.6 1.6", "M14 10a4 4 0 0 0-5.7 0l-3 3A4 4 0 0 0 11 18.7l1.6-1.6"],
  mail: ["M4 5.5h16a1 1 0 0 1 1 1v11a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1v-11a1 1 0 0 1 1-1Z", "m3.5 6.5 8.5 6.5 8.5-6.5"],
  phone: ["M6.6 3.5h2.9l1.4 4-2 1.4a12.5 12.5 0 0 0 6.2 6.2l1.4-2 4 1.4v2.9a2 2 0 0 1-2.2 2A17 17 0 0 1 4.6 5.7a2 2 0 0 1 2-2.2Z"],
  menu: ["M4 7h16", "M4 12h16", "M4 17h16"],
  sparkle: ["M12 3.5 13.9 9l5.6 1.9-5.6 1.9L12 18.4l-1.9-5.6L4.5 10.9 10.1 9 12 3.5Z", "M19 3v3", "M17.5 4.5h3"],
  chart: ["M4 20V4.5", "M4 20h16", "M8 16.5V11", "M12 16.5V7.5", "M16 16.5v-4"],
  flow: ["M6 4.5h5v4H6z", "M13 15.5h5v4h-5z", "M8.5 8.5v4.5a2.5 2.5 0 0 0 2.5 2.5h2", "M15.5 8.5V15.5"],
  inbox: ["M3.5 13.5h4.6l1.4 3h5l1.4-3h4.6", "M5.4 5.5h13.2l2.4 8v5A1.5 1.5 0 0 1 19.5 20h-15A1.5 1.5 0 0 1 3 18.5v-5l2.4-8Z"]
};
function Icon({ name, size = 20, title, className = "", strokeWidth = 1.5, style }) {
  const s = typeof size === "number" ? size : 20;
  if (!name) {
    return /* @__PURE__ */ h(
      "svg",
      {
        width: s,
        height: s,
        viewBox: "0 0 32 32",
        fill: "none",
        className: `xs-brandmark ${className}`,
        role: title ? "img" : void 0,
        "aria-label": title || void 0,
        "aria-hidden": title ? void 0 : "true",
        style
      },
      /* @__PURE__ */ h("rect", { x: "2", y: "2", width: "28", height: "28", rx: "8", fill: "currentColor" }),
      /* @__PURE__ */ h("path", { d: "M16 7.6 22 11v6.2l-6 3.4-6-3.4V11l6-3.4Z", stroke: "var(--xs-color-text-inverse)", strokeWidth: "1.6", strokeLinejoin: "round" }),
      /* @__PURE__ */ h("path", { d: "M16 12.2v3.2M13.2 15.6l2.8 1.6 2.8-1.6", stroke: "var(--xs-color-text-inverse)", strokeWidth: "1.6", strokeLinecap: "round", strokeLinejoin: "round" }),
      /* @__PURE__ */ h("circle", { cx: "16", cy: "11.6", r: "1.5", fill: "var(--xs-color-accent)" }),
      /* @__PURE__ */ h("circle", { cx: "12.8", cy: "16", r: "1.4", fill: "var(--xs-color-text-inverse)" }),
      /* @__PURE__ */ h("circle", { cx: "19.2", cy: "16", r: "1.4", fill: "var(--xs-color-text-inverse)" })
    );
  }
  const paths = PATHS[name] || PATHS.info;
  return /* @__PURE__ */ h(
    "svg",
    {
      width: s,
      height: s,
      viewBox: "0 0 24 24",
      fill: "none",
      stroke: "currentColor",
      strokeWidth,
      strokeLinecap: "round",
      strokeLinejoin: "round",
      className: `xs-icon ${className}`,
      role: title ? "img" : void 0,
      "aria-label": title || void 0,
      "aria-hidden": title ? void 0 : "true",
      focusable: "false",
      style
    },
    paths.map((d, i) => /* @__PURE__ */ h("path", { key: i, d }))
  );
}
var ICON_NAMES = Object.keys(PATHS).concat(["brand"]);

// plugins/xiaosu-workbench/client/src/ui.jsx
var import_react3 = require("react");

// plugins/xiaosu-workbench/client/src/util.js
var import_react2 = require("react");
var ROLE_LABELS = {
  admin: "平台管理员",
  sales: "销售/客户经理",
  engineer: "材料工程师",
  process: "工艺工程师",
  quality: "质量/法规",
  knowledge_admin: "知识运营管理员",
  viewer: "只读访客"
};
var NAV_ITEMS = [
  { id: "home", label: "首页", path: "/", adminOnly: false },
  { id: "customers", label: "客户管理", path: "/customers", adminOnly: false },
  { id: "requirements", label: "需求及方案管理", path: "/requirements", adminOnly: false },
  { id: "knowledge", label: "知识库管理", path: "/knowledge", adminOnly: false },
  { id: "masterData", label: "基础资料", path: "/master-data", adminOnly: false },
  { id: "settings", label: "系统配置", path: "/settings", adminOnly: true }
];
var REQ_STATUS = {
  received: { label: "草稿", tone: "neutral" },
  clarifying: { label: "对话澄清", tone: "info" },
  baseline_confirmed: { label: "G0 已确认", tone: "accent" },
  matching: { label: "产品匹配", tone: "info" },
  optimizing: { label: "R2 同基体优化", tone: "info" },
  researching: { label: "R3 库外探索", tone: "info" },
  recommending: { label: "R1 现有产品推荐", tone: "info" },
  verifying: { label: "证据校核", tone: "info" },
  awaiting_confirm: { label: "待评审", tone: "warning" },
  feedback_triage: { label: "反馈分诊", tone: "warning" },
  delivered: { label: "已封存/交付", tone: "success" },
  needs_evidence: { label: "证据不足", tone: "warning" },
  failed: { label: "失败", tone: "danger" },
  cancelled: { label: "已取消", tone: "neutral" },
  archived: { label: "已归档", tone: "neutral" }
};
var SCHEME_STATUS = {
  draft: { label: "草稿", tone: "neutral" },
  awaiting_g1: { label: "待 G1 方向确认", tone: "warning" },
  awaiting_g2: { label: "待 G2 工程复核", tone: "warning" },
  sealed: { label: "已封存", tone: "success" },
  rejected: { label: "已退回", tone: "danger" },
  superseded: { label: "已被替代", tone: "neutral" }
};
var KA_STATUS = {
  received: { label: "已接收", tone: "neutral" },
  parsing: { label: "解析中", tone: "info" },
  extracted: { label: "已抽取待校对", tone: "info" },
  pending_review: { label: "待审核", tone: "warning" },
  approved: { label: "已审核待发布", tone: "accent" },
  published: { label: "已发布", tone: "success" },
  superseded: { label: "已被替代", tone: "neutral" },
  expired: { label: "已过期", tone: "warning" },
  archived: { label: "已归档", tone: "neutral" },
  retired: { label: "已退役", tone: "neutral" },
  retrieval_blocked: { label: "暂停召回", tone: "danger" },
  rejected: { label: "审核驳回", tone: "danger" },
  failed: { label: "解析失败", tone: "danger" }
};
var ASSET_TYPES = {
  product_document: "产品资料",
  tds: "TDS/技术数据表",
  sds: "SDS/安全数据表",
  formula_doc: "配方资料（受控）",
  process_sop: "工艺/SOP",
  patent: "专利",
  standard: "标准",
  literature: "技术文献",
  regulation: "法规/合规",
  report: "检测/试验报告",
  other: "其他"
};
var CLASSIFICATIONS = { public: "公开", internal: "内部", confidential: "受控", restricted: "机密" };
var MD_STATUS = {
  draft: { label: "草稿", tone: "neutral" },
  pending_review: { label: "待审核", tone: "warning" },
  approved: { label: "已审核", tone: "accent" },
  published: { label: "已发布", tone: "success" },
  expired: { label: "已过期", tone: "warning" },
  superseded: { label: "已被替代", tone: "neutral" },
  archived: { label: "已归档", tone: "neutral" },
  rejected: { label: "已退回", tone: "danger" },
  failed: { label: "失败", tone: "danger" },
  error: { label: "失败", tone: "danger" }
};
var IMPORT_STATUS = {
  precheck: { label: "预检中", tone: "info" },
  queued: { label: "排队中", tone: "info" },
  running: { label: "运行中", tone: "info" },
  paused: { label: "已暂停", tone: "warning" },
  succeeded: { label: "已完成", tone: "success" },
  partial: { label: "部分成功", tone: "warning" },
  failed: { label: "失败", tone: "danger" },
  cancelled: { label: "已取消", tone: "neutral" }
};
var FEEDBACK_CATEGORIES = [
  ["INSUFFICIENT_INFO", "信息不足/需补充澄清"],
  ["REQUIREMENT_CHANGE", "需求变更"],
  ["SWITCH_PRODUCT", "更换现有产品"],
  ["IMPROVE_PROPERTY", "同基体提升物性"],
  ["EXTERNAL_EXPLORATION", "库外证据探索"],
  ["DATA_QUALITY", "数据/证据质量问题"],
  ["NOISE_OR_NEW_RUN", "无关或另起任务"]
];
var FEEDBACK_LABELS = Object.fromEntries(FEEDBACK_CATEGORIES);
var EVIDENCE_LEVELS = {
  A: "已发布标准/TDS/批准记录",
  B: "同行评审文献/专利实施例",
  C: "内部演示资料/待验证线索"
};
var IMPORT_KINDS = [
  { value: "product", label: "产品库" },
  { value: "property", label: "物性表" },
  { value: "formula", label: "配方库" },
  { value: "process", label: "工艺说明" },
  { value: "patent", label: "专利与标准" },
  { value: "literature", label: "技术文献" }
];
var TASK_STATUS = {
  queued: { label: "排队中", tone: "info" },
  pending: { label: "待执行", tone: "info" },
  running: { label: "运行中", tone: "info" },
  succeeded: { label: "成功", tone: "success" },
  success: { label: "成功", tone: "success" },
  completed: { label: "已完成", tone: "success" },
  partial: { label: "部分成功", tone: "warning" },
  failed: { label: "失败", tone: "danger" },
  error: { label: "失败", tone: "danger" },
  cancelled: { label: "已取消", tone: "neutral" },
  paused: { label: "已暂停", tone: "warning" },
  dead_letter: { label: "死信", tone: "danger" },
  skipped: { label: "已跳过", tone: "neutral" },
  warning: { label: "有警告", tone: "warning" }
};
function statusInfo(map, key, fallbackLabel) {
  if (key === void 0 || key === null || key === "") return { label: fallbackLabel || "未知", tone: "neutral" };
  return map[key] || { label: fallbackLabel || String(key), tone: "neutral" };
}
function labelOf(map, key, fallback = "—") {
  if (key === void 0 || key === null || key === "") return fallback;
  return map[key] || fallback;
}
function toDate(v) {
  if (!v) return null;
  if (v instanceof Date) return isNaN(v.getTime()) ? null : v;
  const d = new Date(v);
  return isNaN(d.getTime()) ? null : d;
}
var pad = (n) => String(n).padStart(2, "0");
function fmtDate(v) {
  const d = toDate(v);
  if (!d) return "—";
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}
function fmtDateTime(v) {
  const d = toDate(v);
  if (!d) return "—";
  return `${fmtDate(d)} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}
function fmtNumber(v) {
  const n = Number(v);
  if (v === null || v === void 0 || v === "" || isNaN(n)) return "—";
  return n.toLocaleString("zh-CN", { maximumFractionDigits: 2 });
}
function fmtBytes(n) {
  const v = Number(n);
  if (isNaN(v) || v < 0) return "—";
  if (v < 1024) return `${v} B`;
  if (v < 1024 * 1024) return `${(v / 1024).toFixed(1)} KB`;
  return `${(v / 1024 / 1024).toFixed(1)} MB`;
}
function fmtElapsed(ms) {
  const v = Number(ms);
  if (isNaN(v) || v < 0) return "—";
  const total = Math.floor(v / 1e3);
  const m = Math.floor(total / 60);
  const s = total % 60;
  return m > 0 ? `${m} 分 ${pad(s)} 秒` : `${s} 秒`;
}
function fmtRelative(v) {
  const d = toDate(v);
  if (!d) return "—";
  const diff = Date.now() - d.getTime();
  const abs = Math.abs(diff);
  if (abs < 60 * 1e3) return diff >= 0 ? "刚刚" : "即将";
  if (abs < 3600 * 1e3) return diff > 0 ? `${Math.floor(abs / 6e4)} 分钟前` : `${Math.floor(abs / 6e4)} 分钟后`;
  if (abs < 86400 * 1e3) return diff > 0 ? `${Math.floor(abs / 36e5)} 小时前` : `${Math.floor(abs / 36e5)} 小时后`;
  if (abs < 7 * 86400 * 1e3) return diff > 0 ? `${Math.floor(abs / 864e5)} 天前` : `${Math.floor(abs / 864e5)} 天后`;
  return fmtDate(d);
}
function fmtCost(min, max, currency) {
  if ((min === null || min === void 0 || min === "") && (max === null || max === void 0 || max === "")) return "—";
  const cur = currency || "CNY";
  const f = (x) => x === null || x === void 0 || x === "" ? "—" : fmtNumber(x);
  if (min !== null && min !== void 0 && max !== null && max !== void 0 && Number(min) !== Number(max)) return `${cur} ${f(min)}–${f(max)}`;
  return `${cur} ${f(min !== null && min !== void 0 ? min : max)}`;
}
function initials(name) {
  const s = String(name || "").trim();
  if (!s) return "?";
  if (/^[\x00-\x7f]+$/.test(s)) {
    const parts = s.split(/\s+/).filter(Boolean);
    if (parts.length > 1) return (parts[0][0] + parts[1][0]).toUpperCase();
    return s.slice(0, 2).toUpperCase();
  }
  return s.slice(0, 2);
}
function asText(v) {
  if (v === null || v === void 0) return "";
  if (typeof v === "string") return v;
  if (typeof v === "number" || typeof v === "boolean") return String(v);
  try {
    return JSON.stringify(v);
  } catch (e) {
    return String(v);
  }
}
function valueLabel(v) {
  if (v === null || v === void 0 || v === "") return "—";
  if (typeof v === "boolean") return v ? "是" : "否";
  if (Array.isArray(v)) return v.length ? v.map(valueLabel).join("、") : "—";
  if (typeof v === "object") return asText(v);
  return String(v);
}
function listOf(data) {
  if (!data) return [];
  if (Array.isArray(data)) return data;
  const keys = ["items", "results", "data", "rows", "records", "list"];
  for (const k of keys) {
    if (Array.isArray(data[k])) return data[k];
  }
  return [];
}
function totalOf(data, arr) {
  if (data && typeof data === "object") {
    for (const k of ["total", "count", "total_count"]) {
      if (typeof data[k] === "number") return data[k];
    }
  }
  return (arr || []).length;
}
function normalizeMe(data) {
  const raw = data && data.user ? data.user : data || {};
  const permissions = data && (data.permissions || raw.permissions);
  const perms = Array.isArray(permissions) ? permissions : permissions && typeof permissions === "object" ? Object.keys(permissions).filter((k) => permissions[k]) : [];
  const role = raw.role || "viewer";
  return {
    ...raw,
    id: raw.id || "",
    name: raw.name || "用户",
    role,
    role_label: raw.role_label || ROLE_LABELS[role] || role,
    permissions: perms,
    is_admin: role === "admin" || perms.includes("*"),
    demo_mode: !!(data && (data.demo_mode !== void 0 ? data.demo_mode : data.is_demo)) || !!raw.is_demo,
    tenant: data && (data.tenant || data.tenant_name) || raw.tenant || raw.tenant_id || "",
    tenant_name: data && (data.tenant_name || data.tenant && data.tenant.name) || raw.tenant_name || "",
    unread: (data && (data.unread_notifications ?? data.unread ?? data.notifications_unread)) ?? raw.unread ?? 0
  };
}
function canDo(me, perm) {
  if (!me) return false;
  if (me.role === "admin" || me.is_admin) return true;
  const perms = me.permissions || [];
  if (perms.includes("*")) return true;
  if (perm === "admin") return me.role === "admin";
  if (perm === "settings.read" || perm === "settings.write") return me.role === "admin";
  return perms.includes(perm);
}
function parseHash(hash) {
  let raw = String(hash || "").replace(/^#/, "");
  if (!raw) raw = "/";
  if (raw.startsWith("dsh-app://")) {
    try {
      const u = new URL(raw);
      raw = u.hash ? u.hash.replace(/^#/, "") : u.pathname;
    } catch (e) {
      raw = "/";
    }
  }
  if (!raw.startsWith("/")) raw = `/${raw}`;
  const qi = raw.indexOf("?");
  const pathPart = qi >= 0 ? raw.slice(0, qi) : raw;
  const search = qi >= 0 ? raw.slice(qi + 1) : "";
  const segs = pathPart.split("/").filter(Boolean).map((s) => {
    try {
      return decodeURIComponent(s);
    } catch (e) {
      return s;
    }
  });
  const query = {};
  if (search) {
    const sp = new URLSearchParams(search);
    sp.forEach((v, k) => {
      query[k] = v;
    });
  }
  return { raw: `/${segs.join("/")}`, path: `/${segs.join("/")}`, segs, query, search: qi >= 0 ? search : "" };
}
function currentRoute() {
  try {
    const h2 = window.location.hash;
    if (h2) return parseHash(h2);
  } catch (e) {
  }
  return parseHash("/");
}
function buildHref(path) {
  if (!path) return "#/";
  if (path.startsWith("#")) return path;
  return `#${path.startsWith("/") ? path : `/${path}`}`;
}
function navigateTo(path, opts = {}) {
  const href = buildHref(path);
  try {
    if (opts.replace) {
      const url = `${window.location.pathname}${window.location.search}${href}`;
      window.history.replaceState(null, "", url);
      window.dispatchEvent(new Event("hashchange"));
    } else if (window.location.hash === href) {
      window.dispatchEvent(new Event("hashchange"));
    } else {
      window.location.hash = href;
    }
  } catch (e) {
  }
}
function useHashRoute() {
  const [route, setRoute] = (0, import_react2.useState)(() => currentRoute());
  (0, import_react2.useEffect)(() => {
    const onChange = () => setRoute(currentRoute());
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return route;
}
function buildQueryString(values, defaults) {
  const sp = new URLSearchParams();
  Object.keys(values || {}).forEach((k) => {
    const v = values[k];
    if (v === void 0 || v === null || v === "") return;
    if (defaults && Object.prototype.hasOwnProperty.call(defaults, k) && String(defaults[k]) === String(v)) return;
    sp.append(k, String(v));
  });
  return sp.toString();
}
function useQueryParams(defaults, route, basePath) {
  const q = (0, import_react2.useMemo)(() => ({ ...defaults, ...route.query }), [route.search, basePath]);
  const defaultsRef = (0, import_react2.useRef)(defaults);
  defaultsRef.current = defaults;
  const setQuery = (0, import_react2.useCallback)(
    (patch2, opts = {}) => {
      const next = { ...q, ...patch2 };
      if (opts.resetPage !== false) next.page = defaultsRef.current.page || 1;
      const qs = buildQueryString(next, defaultsRef.current);
      navigateTo(qs ? `${basePath}?${qs}` : basePath, { replace: !!opts.replace });
    },
    [q, basePath]
  );
  const queryString = (0, import_react2.useMemo)(() => {
    const qs = buildQueryString(q, defaults);
    return qs ? `?${qs}` : "";
  }, [q]);
  return [q, setQuery, queryString];
}
function useMedia(query) {
  const get2 = () => {
    try {
      return window.matchMedia(query).matches;
    } catch (e) {
      return true;
    }
  };
  const [matches, setMatches] = (0, import_react2.useState)(get2);
  (0, import_react2.useEffect)(() => {
    let mq;
    try {
      mq = window.matchMedia(query);
    } catch (e) {
      return void 0;
    }
    const onChange = () => setMatches(mq.matches);
    onChange();
    if (mq.addEventListener) mq.addEventListener("change", onChange);
    else if (mq.addListener) mq.addListener(onChange);
    return () => {
      if (mq.removeEventListener) mq.removeEventListener("change", onChange);
      else if (mq.removeListener) mq.removeListener(onChange);
    };
  }, [query]);
  return matches;
}
function useResource(loader, deps) {
  const [state, setState] = (0, import_react2.useState)({ loading: true, error: null, data: null });
  const [tick, setTick] = (0, import_react2.useState)(0);
  const seq = (0, import_react2.useRef)(0);
  (0, import_react2.useEffect)(() => {
    const my = ++seq.current;
    setState((s) => ({ loading: true, error: null, data: s.data }));
    Promise.resolve().then(loader).then((data) => {
      if (my === seq.current) setState({ loading: false, error: null, data });
    }).catch((error) => {
      if (my === seq.current) setState({ loading: false, error, data: null });
    });
    return () => {
      seq.current += 1;
    };
  }, [...deps || [], tick]);
  const reload = (0, import_react2.useCallback)(() => setTick((t) => t + 1), []);
  return { ...state, reload, setState };
}
function setBodyClass(on) {
  try {
    if (on) document.documentElement.classList.add("xs-modal-open");
    else document.documentElement.classList.remove("xs-modal-open");
  } catch (e) {
  }
}

// plugins/xiaosu-workbench/client/src/ui.jsx
function cx(...parts) {
  return parts.filter(Boolean).join(" ");
}
function Button({
  variant = "secondary",
  size = "md",
  icon,
  iconRight,
  loading = false,
  disabled = false,
  children,
  className = "",
  type = "button",
  title,
  ...rest
}) {
  const cls = cx("xs-btn", `xs-btn--${variant}`, size === "sm" ? "xs-btn--compact" : "", className);
  return /* @__PURE__ */ h(
    "button",
    {
      type,
      className: cls,
      disabled: disabled || loading,
      "aria-busy": loading ? "true" : void 0,
      title,
      ...rest
    },
    loading ? /* @__PURE__ */ h(Spinner, { size: 14 }) : icon ? /* @__PURE__ */ h(Icon, { name: icon, size: 16 }) : null,
    children !== void 0 && children !== null && children !== false ? /* @__PURE__ */ h("span", { className: "xs-btn__label" }, children) : null,
    iconRight && !loading ? /* @__PURE__ */ h(Icon, { name: iconRight, size: 16 }) : null
  );
}
function IconButton({ icon, label, onClick, size = 18, className = "", disabled, variant = "ghost", ...rest }) {
  return /* @__PURE__ */ h(
    "button",
    {
      type: "button",
      className: cx("xs-icon-btn", `xs-icon-btn--${variant}`, className),
      "aria-label": label,
      title: label,
      onClick,
      disabled,
      ...rest
    },
    /* @__PURE__ */ h(Icon, { name: icon, size })
  );
}
function Spinner({ size = 16, label }) {
  return /* @__PURE__ */ h("span", { className: "xs-spinner", style: { width: size, height: size }, role: label ? "status" : void 0, "aria-label": label || void 0, "aria-hidden": label ? void 0 : "true" });
}
function Badge({ tone = "neutral", children, icon, className = "", title }) {
  return /* @__PURE__ */ h("span", { className: cx("xs-badge", `xs-badge--${tone}`, className), title }, icon ? /* @__PURE__ */ h(Icon, { name: icon, size: 12 }) : /* @__PURE__ */ h("span", { className: "xs-badge__dot", "aria-hidden": "true" }), /* @__PURE__ */ h("span", null, children));
}
function StatusBadge({ map, status, fallback, title }) {
  const info = statusInfo(map, status, fallback);
  return /* @__PURE__ */ h(Badge, { tone: info.tone, title }, info.label);
}
function Pill({ selected = false, onClick, children, className = "", ...rest }) {
  return /* @__PURE__ */ h(
    "button",
    {
      type: "button",
      className: cx("xs-pill", selected ? "xs-pill--selected" : "", className),
      "aria-pressed": selected ? "true" : "false",
      onClick,
      ...rest
    },
    children
  );
}
var Input = (props) => {
  const { invalid, className = "", ...rest } = props;
  return /* @__PURE__ */ h("input", { className: cx("xs-input", className), "aria-invalid": invalid ? "true" : void 0, ...rest });
};
var Textarea = (props) => {
  const { invalid, className = "", rows = 4, ...rest } = props;
  return /* @__PURE__ */ h("textarea", { className: cx("xs-textarea", className), rows, "aria-invalid": invalid ? "true" : void 0, ...rest });
};
var Select = (props) => {
  const { invalid, className = "", children, ...rest } = props;
  return /* @__PURE__ */ h("select", { className: cx("xs-select", className), "aria-invalid": invalid ? "true" : void 0, ...rest }, children);
};
function Field({ label, htmlFor, required, error, hint, children, className = "", hideLabel, action }) {
  const errorId = error ? `${htmlFor || "xs-field"}-error` : void 0;
  const hintId = hint ? `${htmlFor || "xs-field"}-hint` : void 0;
  return /* @__PURE__ */ h("div", { className: cx("xs-field", error ? "xs-field--error" : "", className) }, !hideLabel ? /* @__PURE__ */ h("div", { className: "xs-field__top" }, /* @__PURE__ */ h("label", { className: "xs-field__label", htmlFor }, label, required ? /* @__PURE__ */ h("span", { className: "xs-field__req", "aria-hidden": "true" }, " *") : null), action) : null, children, hint ? /* @__PURE__ */ h("div", { className: "xs-field__hint", id: hintId }, hint) : null, error ? /* @__PURE__ */ h("div", { className: "xs-field__error", id: errorId, role: "alert" }, /* @__PURE__ */ h(Icon, { name: "alert", size: 13 }), /* @__PURE__ */ h("span", null, error)) : null);
}
function Checkbox2({ checked, onChange, label, disabled, hint, id, ...rest }) {
  return /* @__PURE__ */ h("label", { className: cx("xs-check", disabled ? "is-disabled" : ""), htmlFor: id }, /* @__PURE__ */ h(
    "input",
    {
      id,
      type: "checkbox",
      checked: !!checked,
      disabled,
      onChange: (e) => onChange && onChange(e.target.checked, e),
      ...rest
    }
  ), /* @__PURE__ */ h("span", { className: "xs-check__label" }, label, hint ? /* @__PURE__ */ h("span", { className: "xs-check__hint" }, hint) : null));
}
function Switch({ checked, onChange, label, disabled, id, describedBy }) {
  return /* @__PURE__ */ h("label", { className: cx("xs-switch", disabled ? "is-disabled" : ""), htmlFor: id }, /* @__PURE__ */ h(
    "input",
    {
      id,
      type: "checkbox",
      role: "switch",
      className: "xs-switch__input",
      checked: !!checked,
      disabled,
      "aria-describedby": describedBy,
      onChange: (e) => onChange && onChange(e.target.checked, e)
    }
  ), /* @__PURE__ */ h("span", { className: "xs-switch__track", "aria-hidden": "true" }, /* @__PURE__ */ h("span", { className: "xs-switch__thumb" })), label ? /* @__PURE__ */ h("span", { className: "xs-switch__label" }, label) : null);
}
function PageHeader({ eyebrow, title, description, actions, children, back }) {
  return /* @__PURE__ */ h("header", { className: "xs-page-header" }, /* @__PURE__ */ h("div", { className: "xs-page-header__main" }, back ? /* @__PURE__ */ h("button", { type: "button", className: "xs-back", onClick: back.onClick }, /* @__PURE__ */ h(Icon, { name: "arrowLeft", size: 14 }), back.label || "返回") : null, eyebrow ? /* @__PURE__ */ h("div", { className: "xs-eyebrow" }, eyebrow) : null, /* @__PURE__ */ h("h1", { className: "xs-page-header__title" }, title), description ? /* @__PURE__ */ h("p", { className: "xs-page-header__desc" }, description) : null, children), actions ? /* @__PURE__ */ h("div", { className: "xs-page-header__actions" }, actions) : null);
}
function Card({ title, subtitle, actions, children, className = "", bodyClassName = "", as = "section", pad: pad2 = true, ...rest }) {
  const Tag = as;
  return /* @__PURE__ */ h(Tag, { className: cx("xs-card", pad2 ? "" : "xs-card--flush", className), ...rest }, title || actions ? /* @__PURE__ */ h("div", { className: "xs-card__head" }, /* @__PURE__ */ h("div", { className: "xs-card__heading" }, title ? /* @__PURE__ */ h("h2", { className: "xs-card__title" }, title) : null, subtitle ? /* @__PURE__ */ h("p", { className: "xs-card__subtitle" }, subtitle) : null), actions ? /* @__PURE__ */ h("div", { className: "xs-card__actions" }, actions) : null) : null, /* @__PURE__ */ h("div", { className: bodyClassName }, children));
}
function Skeleton({ width, height = 12, radius = 6, className = "", style }) {
  return /* @__PURE__ */ h(
    "span",
    {
      className: cx("xs-skeleton", className),
      style: { width: width === void 0 ? "100%" : width, height, borderRadius: radius, ...style || {} },
      "aria-hidden": "true"
    }
  );
}
function LoadingBlock({ label = "正在加载…", rows = 3 }) {
  return /* @__PURE__ */ h("div", { className: "xs-loading-block", role: "status", "aria-live": "polite", "aria-label": label }, /* @__PURE__ */ h("span", { className: "xs-sr-only" }, label), Array.from({ length: rows }).map((_, i) => /* @__PURE__ */ h("div", { className: "xs-loading-block__row", key: i }, /* @__PURE__ */ h(Skeleton, { width: i === 0 ? "38%" : `${60 + i * 13 % 28}%`, height: i === 0 ? 16 : 12 }), /* @__PURE__ */ h(Skeleton, { width: "100%", height: 10 }))));
}
function EmptyState2({ icon = "inbox", title, description, action, children, compact = false, tone = "neutral" }) {
  return /* @__PURE__ */ h("div", { className: cx("xs-empty", compact ? "xs-empty--compact" : "", `xs-empty--${tone}`) }, /* @__PURE__ */ h("div", { className: "xs-empty__icon", "aria-hidden": "true" }, /* @__PURE__ */ h(Icon, { name: icon, size: 24 })), /* @__PURE__ */ h("div", { className: "xs-empty__title" }, title), description ? /* @__PURE__ */ h("p", { className: "xs-empty__desc" }, description) : null, action ? /* @__PURE__ */ h("div", { className: "xs-empty__action" }, action) : null, children);
}
function ErrorState({ error, onRetry, title = "加载失败", compact = false, children }) {
  const msg = typeof error === "string" ? error : errorText(error);
  const meta = typeof error === "string" ? "" : errorMeta(error);
  return /* @__PURE__ */ h("div", { className: cx("xs-error-state", compact ? "xs-error-state--compact" : ""), role: "alert" }, /* @__PURE__ */ h("div", { className: "xs-error-state__icon", "aria-hidden": "true" }, /* @__PURE__ */ h(Icon, { name: "alert", size: 22 })), /* @__PURE__ */ h("div", { className: "xs-error-state__body" }, /* @__PURE__ */ h("div", { className: "xs-error-state__title" }, title), /* @__PURE__ */ h("p", { className: "xs-error-state__msg" }, msg), meta ? /* @__PURE__ */ h("p", { className: "xs-error-state__meta" }, meta) : null, children, onRetry ? /* @__PURE__ */ h("div", { className: "xs-error-state__actions" }, /* @__PURE__ */ h(Button, { icon: "refresh", onClick: onRetry }, "重试")) : null));
}
function Notice({ tone = "info", title, children, icon, action, onClose, className = "" }) {
  const ico = icon || (tone === "danger" ? "alert" : tone === "warning" ? "alert" : tone === "success" ? "checkCircle" : "info");
  return /* @__PURE__ */ h("div", { className: cx("xs-notice", `xs-notice--${tone}`, className), role: tone === "danger" ? "alert" : "note" }, /* @__PURE__ */ h("span", { className: "xs-notice__icon", "aria-hidden": "true" }, /* @__PURE__ */ h(Icon, { name: ico, size: 16 })), /* @__PURE__ */ h("div", { className: "xs-notice__body" }, title ? /* @__PURE__ */ h("div", { className: "xs-notice__title" }, title) : null, children ? /* @__PURE__ */ h("div", { className: "xs-notice__content" }, children) : null, action ? /* @__PURE__ */ h("div", { className: "xs-notice__action" }, action) : null), onClose ? /* @__PURE__ */ h(IconButton, { icon: "close", label: "关闭提示", onClick: onClose, size: 16 }) : null);
}
function Progress({ value, tone = "info", label, showValue = true, height, className = "" }) {
  const raw = Number(value);
  const pct = isNaN(raw) ? 0 : Math.max(0, Math.min(100, raw));
  return /* @__PURE__ */ h("div", { className: cx("xs-progress-wrap", className) }, label || showValue ? /* @__PURE__ */ h("div", { className: "xs-progress-head" }, label ? /* @__PURE__ */ h("span", { className: "xs-progress-label" }, label) : /* @__PURE__ */ h("span", null), showValue ? /* @__PURE__ */ h("span", { className: "xs-progress-value" }, Math.round(pct), "%") : null) : null, /* @__PURE__ */ h(
    "div",
    {
      className: cx("xs-progress", `xs-progress--${tone}`),
      role: "progressbar",
      "aria-valuemin": 0,
      "aria-valuemax": 100,
      "aria-valuenow": Math.round(pct),
      "aria-label": label || "进度",
      style: height ? { height } : void 0
    },
    /* @__PURE__ */ h("span", { className: "xs-progress__bar", style: { width: `${pct}%` } })
  ));
}
function Tabs({ tabs, active, onChange, label = "页面标签", className = "", right }) {
  return /* @__PURE__ */ h("div", { className: cx("xs-tabs-row", className) }, /* @__PURE__ */ h("div", { className: "xs-tabs", role: "tablist", "aria-label": label }, tabs.map((t) => {
    const id = t.id;
    const selected = active === id;
    return /* @__PURE__ */ h(
      "button",
      {
        key: id,
        type: "button",
        role: "tab",
        id: `xs-tab-${id}`,
        "aria-selected": selected ? "true" : "false",
        "aria-controls": t.panelId || `xs-tabpanel-${id}`,
        tabIndex: selected ? 0 : -1,
        className: cx("xs-tab", selected ? "xs-tab--active" : ""),
        onClick: () => onChange(id),
        onKeyDown: (e) => {
          if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
          e.preventDefault();
          const idx = tabs.findIndex((x) => x.id === active);
          const next = tabs[(idx + (e.key === "ArrowRight" ? 1 : tabs.length - 1)) % tabs.length];
          if (next) {
            onChange(next.id);
            window.setTimeout(() => {
              const el = document.getElementById(`xs-tab-${next.id}`);
              if (el) el.focus();
            }, 0);
          }
        }
      },
      t.icon ? /* @__PURE__ */ h(Icon, { name: t.icon, size: 16 }) : null,
      /* @__PURE__ */ h("span", null, t.label),
      t.count !== void 0 && t.count !== null ? /* @__PURE__ */ h("span", { className: "xs-tab__count" }, t.count) : null
    );
  })), right ? /* @__PURE__ */ h("div", { className: "xs-tabs-row__right" }, right) : null);
}
function Pagination({ page = 1, pageSize = 20, total = 0, onChange, onPageSize, pageSizes = [20, 50, 100], label = "分页" }) {
  const totalPages = Math.max(1, Math.ceil((Number(total) || 0) / (Number(pageSize) || 20)));
  const cur = Math.min(Math.max(1, Number(page) || 1), totalPages);
  return /* @__PURE__ */ h("nav", { className: "xs-pagination", "aria-label": label }, /* @__PURE__ */ h("div", { className: "xs-pagination__info" }, "共 ", /* @__PURE__ */ h("strong", null, Number(total) || 0), " 条 · 第 ", cur, " / ", totalPages, " 页"), /* @__PURE__ */ h("div", { className: "xs-pagination__controls" }, onPageSize ? /* @__PURE__ */ h("label", { className: "xs-pagination__size" }, /* @__PURE__ */ h("span", null, "每页"), /* @__PURE__ */ h(Select, { value: String(pageSize), onChange: (e) => onPageSize(Number(e.target.value)), "aria-label": "每页条数" }, pageSizes.map((s) => /* @__PURE__ */ h("option", { key: s, value: s }, s, " 条")))) : null, /* @__PURE__ */ h(Button, { size: "sm", icon: "chevronLeft", disabled: cur <= 1, onClick: () => onChange && onChange(cur - 1) }, "上一页"), /* @__PURE__ */ h(Button, { size: "sm", iconRight: "chevronRight", disabled: cur >= totalPages, onClick: () => onChange && onChange(cur + 1) }, "下一页")));
}
function Stepper({ steps, current = 1, label = "步骤" }) {
  return /* @__PURE__ */ h("ol", { className: "xs-steps", "aria-label": label }, steps.map((s, i) => {
    const n = i + 1;
    const state = n < current ? "done" : n === current ? "current" : "todo";
    return /* @__PURE__ */ h("li", { key: n, className: cx("xs-step", `xs-step--${state}`), "aria-current": state === "current" ? "step" : void 0 }, /* @__PURE__ */ h("span", { className: "xs-step__num" }, state === "done" ? /* @__PURE__ */ h(Icon, { name: "check", size: 13 }) : n), /* @__PURE__ */ h("span", { className: "xs-step__label" }, s));
  }));
}
function Avatar({ name, size = 32, title }) {
  const s = typeof size === "number" ? `${size}px` : size;
  return /* @__PURE__ */ h("span", { className: "xs-avatar", style: { width: s, height: s, fontSize: Math.max(11, Number(size) * 0.36 || 12) }, "aria-hidden": title ? void 0 : "true", "aria-label": title || void 0, title: title || void 0 }, initials(name));
}
function CopyText({ text, label = "复制", className = "" }) {
  const [done, setDone] = (0, import_react3.useState)(false);
  return /* @__PURE__ */ h(
    "button",
    {
      type: "button",
      className: cx("xs-copy", className),
      title: label,
      "aria-label": label,
      onClick: async () => {
        try {
          if (navigator.clipboard && navigator.clipboard.writeText) await navigator.clipboard.writeText(String(text || ""));
          setDone(true);
          window.setTimeout(() => setDone(false), 1600);
        } catch (e) {
        }
      }
    },
    /* @__PURE__ */ h(Icon, { name: done ? "check" : "copy", size: 13 }),
    /* @__PURE__ */ h("span", { className: "xs-sr-only" }, done ? "已复制" : label)
  );
}
var dialogStack = [];
var lockCount = 0;
function lockScroll() {
  lockCount += 1;
  setBodyClass(true);
}
function unlockScroll() {
  lockCount = Math.max(0, lockCount - 1);
  if (lockCount === 0) setBodyClass(false);
}
var FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]):not([type="hidden"]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';
function getFocusable(root) {
  if (!root) return [];
  return Array.from(root.querySelectorAll(FOCUSABLE)).filter((el) => el.offsetParent !== null || el === document.activeElement);
}
function useDialog(open, onEscape, containerRef) {
  const escRef = (0, import_react3.useRef)(onEscape);
  escRef.current = onEscape;
  (0, import_react3.useEffect)(() => {
    if (!open) return void 0;
    const id = Symbol("dialog");
    dialogStack.push(id);
    const prev = document.activeElement;
    lockScroll();
    const timer = window.setTimeout(() => {
      const root = containerRef.current;
      if (!root) return;
      const target = root.querySelector("[data-autofocus]") || getFocusable(root)[0] || root;
      if (target && target.focus) {
        try {
          target.focus({ preventScroll: false });
        } catch (e) {
          target.focus();
        }
      }
    }, 40);
    const onKey = (e) => {
      if (dialogStack[dialogStack.length - 1] !== id) return;
      const root = containerRef.current;
      if (!root) return;
      if (e.key === "Escape") {
        e.preventDefault();
        e.stopPropagation();
        if (escRef.current) escRef.current();
        return;
      }
      if (e.key === "Tab") {
        const items = getFocusable(root);
        if (!items.length) {
          e.preventDefault();
          root.focus();
          return;
        }
        const first = items[0];
        const last = items[items.length - 1];
        const activeEl = document.activeElement;
        if (e.shiftKey) {
          if (activeEl === first || !root.contains(activeEl)) {
            e.preventDefault();
            last.focus();
          }
        } else if (activeEl === last || !root.contains(activeEl)) {
          e.preventDefault();
          first.focus();
        }
      }
    };
    document.addEventListener("keydown", onKey, true);
    return () => {
      window.clearTimeout(timer);
      document.removeEventListener("keydown", onKey, true);
      const idx = dialogStack.indexOf(id);
      if (idx >= 0) dialogStack.splice(idx, 1);
      unlockScroll();
      if (prev && prev.focus && document.contains(prev)) {
        try {
          prev.focus();
        } catch (e) {
        }
      }
    };
  }, [open]);
}
function useUnsavedGuard({ dirty, onSaveDraft, onClose }) {
  const [confirming, setConfirming] = (0, import_react3.useState)(false);
  const [saving, setSaving] = (0, import_react3.useState)(false);
  (0, import_react3.useEffect)(() => {
    if (!confirming) return;
  }, [confirming]);
  const requestClose = () => {
    if (dirty) {
      if (onSaveDraft) {
        setConfirming(true);
        return;
      }
    }
    if (onClose) onClose();
  };
  const confirmButtons = confirming ? /* @__PURE__ */ h("div", { className: "xs-guard", role: "alertdialog", "aria-label": "未保存内容确认" }, /* @__PURE__ */ h("div", { className: "xs-guard__icon", "aria-hidden": "true" }, /* @__PURE__ */ h(Icon, { name: "alert", size: 22 })), /* @__PURE__ */ h("h3", { className: "xs-guard__title" }, "有未保存的内容"), /* @__PURE__ */ h("p", { className: "xs-guard__desc" }, "关闭后本次填写的内容会丢失。可以保存草稿后关闭，或继续编辑。"), /* @__PURE__ */ h("div", { className: "xs-guard__actions" }, /* @__PURE__ */ h(Button, { onClick: () => setConfirming(false), disabled: saving }, "继续编辑"), onSaveDraft ? /* @__PURE__ */ h(
    Button,
    {
      variant: "primary",
      loading: saving,
      onClick: async () => {
        setSaving(true);
        try {
          const ok = await onSaveDraft();
          if (ok !== false) {
            setConfirming(false);
            if (onClose) onClose();
          }
        } catch (e) {
        } finally {
          setSaving(false);
        }
      }
    },
    "保存草稿并关闭"
  ) : null, /* @__PURE__ */ h(
    Button,
    {
      variant: "danger",
      disabled: saving,
      onClick: () => {
        setConfirming(false);
        if (onClose) onClose();
      }
    },
    "放弃并关闭"
  ))) : null;
  return { confirming, requestClose, confirmView: confirmButtons, setConfirming, saving };
}
function Modal({
  open,
  title,
  subtitle,
  children,
  footer,
  onClose,
  size = "wide",
  labelledBy,
  icon,
  dirty = false,
  onSaveDraft,
  discardLabel,
  className = "",
  bodyClassName = "",
  hideClose = false,
  guardTitle
}) {
  const ref = (0, import_react3.useRef)(null);
  const titleId = (0, import_react3.useId)();
  const guard = useUnsavedGuard({ dirty, onSaveDraft, onClose: () => onClose && onClose() });
  useDialog(open, () => {
    if (guard.confirming) guard.setConfirming(false);
    else guard.requestClose();
  }, ref);
  if (!open) return null;
  return /* @__PURE__ */ h("div", { className: cx("xs-overlay", "xs-overlay--dialog"), role: "presentation" }, /* @__PURE__ */ h(
    "div",
    {
      ref,
      className: cx("xs-dialog", `xs-dialog--${size}`, className),
      role: "dialog",
      "aria-modal": "true",
      "aria-labelledby": labelledBy || titleId,
      tabIndex: -1
    },
    guard.confirming ? guard.confirmView : /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h("div", { className: "xs-dialog__head" }, /* @__PURE__ */ h("div", { className: "xs-dialog__heading" }, icon ? /* @__PURE__ */ h("span", { className: "xs-dialog__icon", "aria-hidden": "true" }, /* @__PURE__ */ h(Icon, { name: icon, size: 20 })) : null, /* @__PURE__ */ h("div", null, /* @__PURE__ */ h("h2", { className: "xs-dialog__title", id: titleId }, title), subtitle ? /* @__PURE__ */ h("p", { className: "xs-dialog__subtitle" }, subtitle) : null)), !hideClose ? /* @__PURE__ */ h(IconButton, { icon: "close", label: "关闭对话框", onClick: guard.requestClose }) : null), /* @__PURE__ */ h("div", { className: cx("xs-dialog__body", bodyClassName) }, children), footer ? /* @__PURE__ */ h("div", { className: "xs-dialog__footer" }, footer) : null)
  ));
}
function Drawer({
  open,
  title,
  subtitle,
  children,
  footer,
  onClose,
  size = "md",
  dirty = false,
  onSaveDraft,
  labelledBy,
  icon,
  bodyClassName = ""
}) {
  const ref = (0, import_react3.useRef)(null);
  const titleId = (0, import_react3.useId)();
  const guard = useUnsavedGuard({ dirty, onSaveDraft, onClose: () => onClose && onClose() });
  useDialog(open, () => {
    if (guard.confirming) guard.setConfirming(false);
    else guard.requestClose();
  }, ref);
  if (!open) return null;
  return /* @__PURE__ */ h("div", { className: "xs-overlay xs-overlay--drawer", role: "presentation", onMouseDown: (e) => e.target === e.currentTarget && guard.requestClose() }, /* @__PURE__ */ h(
    "aside",
    {
      ref,
      className: cx("xs-drawer", `xs-drawer--${size}`),
      role: "dialog",
      "aria-modal": "true",
      "aria-labelledby": labelledBy || titleId,
      tabIndex: -1
    },
    guard.confirming ? guard.confirmView : /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h("div", { className: "xs-drawer__head" }, /* @__PURE__ */ h("div", { className: "xs-drawer__heading" }, icon ? /* @__PURE__ */ h("span", { className: "xs-drawer__icon", "aria-hidden": "true" }, /* @__PURE__ */ h(Icon, { name: icon, size: 18 })) : null, /* @__PURE__ */ h("div", null, /* @__PURE__ */ h("h2", { className: "xs-drawer__title", id: titleId }, title), subtitle ? /* @__PURE__ */ h("p", { className: "xs-drawer__subtitle" }, subtitle) : null)), /* @__PURE__ */ h(IconButton, { icon: "close", label: "关闭抽屉", onClick: guard.requestClose })), /* @__PURE__ */ h("div", { className: cx("xs-drawer__body", bodyClassName) }, children), footer ? /* @__PURE__ */ h("div", { className: "xs-drawer__footer" }, footer) : null)
  ));
}
function ConfirmDialog({
  open,
  title,
  children,
  message,
  confirmLabel = "确认",
  cancelLabel = "取消",
  tone = "primary",
  loading = false,
  onConfirm,
  onClose,
  icon = "alert"
}) {
  return /* @__PURE__ */ h(
    Modal,
    {
      open,
      title,
      onClose,
      size: "confirm",
      icon,
      footer: /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(Button, { onClick: onClose, disabled: loading }, cancelLabel), /* @__PURE__ */ h(Button, { variant: tone, loading, onClick: onConfirm }, confirmLabel))
    },
    message ? /* @__PURE__ */ h("p", { className: "xs-confirm__msg" }, message) : null,
    children
  );
}
function ActionsMenu({ items = [], label = "更多操作", icon = "more", align = "right", buttonLabel, variant = "secondary", size = "md", className = "" }) {
  const [open, setOpen] = (0, import_react3.useState)(false);
  const ref = (0, import_react3.useRef)(null);
  (0, import_react3.useEffect)(() => {
    if (!open) return void 0;
    const onDoc = (e) => {
      if (ref.current && !ref.current.contains(e.target)) setOpen(false);
    };
    const onKey = (e) => {
      if (e.key === "Escape") {
        setOpen(false);
        const btn = ref.current && ref.current.querySelector("button");
        if (btn) btn.focus();
      }
    };
    document.addEventListener("mousedown", onDoc);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDoc);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);
  const visible = items.filter(Boolean);
  if (!visible.length) return null;
  return /* @__PURE__ */ h("div", { className: cx("xs-menu-wrap", className), ref }, buttonLabel ? /* @__PURE__ */ h(Button, { size, icon, iconRight: "chevronDown", "aria-haspopup": "menu", "aria-expanded": open ? "true" : "false", onClick: () => setOpen((v) => !v) }, buttonLabel) : /* @__PURE__ */ h(IconButton, { icon, label, "aria-haspopup": "menu", "aria-expanded": open ? "true" : "false", onClick: () => setOpen((v) => !v) }), open ? /* @__PURE__ */ h("div", { className: cx("xs-menu", align === "left" ? "xs-menu--left" : ""), role: "menu", "aria-label": label }, visible.map(
    (it, i) => it.divider ? /* @__PURE__ */ h("div", { className: "xs-menu__divider", key: `d${i}`, role: "separator" }) : /* @__PURE__ */ h(
      "button",
      {
        key: it.key || it.label || i,
        type: "button",
        role: "menuitem",
        className: cx("xs-menu__item", it.danger ? "xs-menu__item--danger" : ""),
        disabled: it.disabled,
        title: it.title || it.hint,
        onClick: () => {
          setOpen(false);
          if (it.onClick) it.onClick();
        }
      },
      it.icon ? /* @__PURE__ */ h(Icon, { name: it.icon, size: 16 }) : null,
      /* @__PURE__ */ h("span", { className: "xs-menu__text" }, it.label, it.hint ? /* @__PURE__ */ h("span", { className: "xs-menu__hint" }, it.hint) : null)
    )
  )) : null);
}
function Toaster({ toasts, onDismiss }) {
  return /* @__PURE__ */ h("div", { className: "xs-toaster", "aria-live": "polite", "aria-atomic": "false" }, toasts.map((t) => /* @__PURE__ */ h("div", { key: t.id, className: cx("xs-toast", `xs-toast--${t.kind || "info"}`), role: t.kind === "error" ? "alert" : "status" }, /* @__PURE__ */ h("span", { className: "xs-toast__icon", "aria-hidden": "true" }, /* @__PURE__ */ h(Icon, { name: t.kind === "error" ? "xCircle" : t.kind === "success" ? "checkCircle" : t.kind === "warning" ? "alert" : "info", size: 18 })), /* @__PURE__ */ h("div", { className: "xs-toast__body" }, /* @__PURE__ */ h("div", { className: "xs-toast__msg" }, t.message), t.detail ? /* @__PURE__ */ h("div", { className: "xs-toast__detail" }, t.detail) : null), /* @__PURE__ */ h(IconButton, { icon: "close", label: "关闭通知", size: 15, onClick: () => onDismiss && onDismiss(t.id) }))));
}
function ReportPreview({ src, title = "HTML 报告预览", onRetry, onOpen, onDownload, height = 560, note, className = "", emptyText }) {
  const [state, setState] = (0, import_react3.useState)(src ? "loading" : "empty");
  const [nonce, setNonce] = (0, import_react3.useState)(0);
  const iframeRef = (0, import_react3.useRef)(null);
  (0, import_react3.useEffect)(() => {
    setState(src ? "loading" : "empty");
  }, [src, nonce]);
  if (!src) {
    return /* @__PURE__ */ h("div", { className: cx("xs-report-frame xs-report-frame--empty", className) }, /* @__PURE__ */ h(EmptyState2, { icon: "file", title: emptyText || "报告尚未生成", description: "生成方案后，这里会显示服务端渲染的 HTML 报告预览。", action: onRetry ? /* @__PURE__ */ h(Button, { icon: "refresh", onClick: onRetry }, "重试生成") : null, compact: true }));
  }
  return /* @__PURE__ */ h("div", { className: cx("xs-report-frame", className) }, /* @__PURE__ */ h("div", { className: "xs-report-frame__bar" }, /* @__PURE__ */ h("div", { className: "xs-report-frame__status", role: "status", "aria-live": "polite" }, state === "loading" ? /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(Spinner, { size: 14 }), " 报告加载中…") : null, state === "ready" ? /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(Icon, { name: "checkCircle", size: 14 }), " 报告已加载（沙箱内只读预览）") : null, state === "error" ? /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(Icon, { name: "alert", size: 14 }), " 报告加载失败或被浏览器拦截") : null), /* @__PURE__ */ h("div", { className: "xs-report-frame__actions" }, onOpen ? /* @__PURE__ */ h(Button, { size: "sm", icon: "external", onClick: onOpen }, "新窗口打开") : null, onDownload ? /* @__PURE__ */ h(Button, { size: "sm", icon: "download", onClick: onDownload }, "下载") : null, /* @__PURE__ */ h(
    Button,
    {
      size: "sm",
      icon: "refresh",
      onClick: () => {
        setNonce((n) => n + 1);
        setState("loading");
        if (onRetry) onRetry();
      }
    },
    "重试"
  ))), state === "error" ? /* @__PURE__ */ h("div", { className: "xs-report-frame__fallback" }, /* @__PURE__ */ h(
    ErrorState,
    {
      title: "报告未能在内嵌预览中显示",
      error: "可能是报告仍在生成、访问密钥已失效，或浏览器阻止了内嵌页面。可重试，或使用“新窗口打开”/“下载”查看。",
      onRetry: () => {
        setNonce((n) => n + 1);
        setState("loading");
      },
      compact: true
    }
  )) : null, /* @__PURE__ */ h(
    "iframe",
    {
      key: nonce,
      ref: iframeRef,
      className: cx("xs-report-frame__iframe", state === "error" ? "is-hidden" : ""),
      src,
      title,
      sandbox: "allow-popups allow-popups-to-escape-sandbox",
      referrerPolicy: "no-referrer",
      loading: "lazy",
      onLoad: () => {
        setState("ready");
      },
      onError: () => setState("error"),
      style: { height }
    }
  ), note ? /* @__PURE__ */ h("p", { className: "xs-report-frame__note" }, note) : null);
}
function TableWrap({ children, label, className = "", tableClassName = "" }) {
  return /* @__PURE__ */ h("div", { className: cx("xs-table-wrap", className), role: "region", "aria-label": label || "数据表格", tabIndex: 0 }, /* @__PURE__ */ h("table", { className: cx("xs-table", tableClassName) }, children));
}
function Th({ children, className = "", sort, onSort, align, scope = "col", ...rest }) {
  return /* @__PURE__ */ h("th", { scope, className: cx(align === "right" ? "xs-table__num" : "", className), "aria-sort": sort ? sort.ariaSort : void 0, ...rest }, onSort ? /* @__PURE__ */ h("button", { type: "button", className: "xs-th-sort", onClick: onSort, title: sort && sort.title ? sort.title : "点击排序" }, children, /* @__PURE__ */ h(Icon, { name: sort && sort.dir === "asc" ? "chevronUp" : "chevronDown", size: 12 })) : children);
}
function DetailList({ items, columns = 2, className = "" }) {
  return /* @__PURE__ */ h("dl", { className: cx("xs-detail-list", `xs-detail-list--cols-${columns}`, className) }, (items || []).filter((it) => it).map((it, i) => /* @__PURE__ */ h("div", { key: it.label || i, className: cx("xs-detail-list__item", it.wide ? "xs-detail-list__item--wide" : "") }, /* @__PURE__ */ h("dt", null, it.label), /* @__PURE__ */ h("dd", null, it.value === void 0 || it.value === null || it.value === "" ? "—" : it.value))));
}
function sortMeta(sort, field) {
  const parts = String(sort || "").split("_");
  const isThis = parts[0] === field;
  return {
    dir: isThis ? parts[1] : "",
    ariaSort: isThis ? parts[1] === "asc" ? "ascending" : "descending" : "none",
    title: isThis ? parts[1] === "asc" ? "当前升序，点击切换为降序" : "当前降序，点击切换为升序" : "点击按此列排序"
  };
}

// plugins/xiaosu-workbench/client/src/Assistant.jsx
var import_react4 = require("react");
var ASSISTANT_CHIPS = [
  { label: "客户数", query: "现在有多少客户？" },
  { label: "进行中需求", query: "当前进行中的需求有哪些？" },
  { label: "待我确认", query: "哪些方案等我确认？" },
  { label: "某产品物性", query: "查询已发布产品的关键物性数据" },
  { label: "任务状态", query: "最近的定时任务运行状态如何？" },
  { label: "知识同步进度", query: "知识库同步和审核进度如何？" }
];
function safeArray(v) {
  if (Array.isArray(v)) return v;
  if (v === null || v === void 0 || v === "") return [];
  return [v];
}
function normalizeTable(t) {
  if (!t) return null;
  let cols = t.columns || t.headers || t.fields || [];
  let rows = t.rows || t.items || t.data || [];
  if (!Array.isArray(rows) || !rows.length) return null;
  if (!Array.isArray(cols) || !cols.length) {
    if (typeof rows[0] === "object" && !Array.isArray(rows[0])) cols = Object.keys(rows[0]);
    else return null;
  }
  const columns = cols.map((c) => {
    if (typeof c === "string") return { key: c, label: c };
    return { key: c.key || c.field || c.name || c.label || "", label: c.label || c.title || c.key || c.name || "" };
  });
  const normalizedRows = rows.map((r) => {
    if (Array.isArray(r)) return r;
    if (r && typeof r === "object") return columns.map((c) => r[c.key] === void 0 || r[c.key] === null ? "—" : r[c.key]);
    return [r];
  });
  return { columns, rows: normalizedRows };
}
function normalizeDefs(defs) {
  if (!defs) return [];
  if (Array.isArray(defs)) return defs.map((d) => typeof d === "string" ? { label: "", text: d } : { label: d.label || d.name || d.title || d.key || "", text: d.text || d.value || d.description || d.content || "" }).filter((d) => d.text);
  if (typeof defs === "object") return Object.keys(defs).map((k) => ({ label: k, text: defs[k] }));
  return [{ label: "", text: String(defs) }];
}
function normalizeLinks(links) {
  return safeArray(links).map((l) => {
    if (typeof l === "string") return { label: l, href: l };
    return { label: l.label || l.title || l.name || "查看", href: l.href || l.url || l.path || l.link || "" };
  }).filter((l) => l.href);
}
function normalizeFollowUps(v) {
  return safeArray(v).map((x) => typeof x === "string" ? x : x.label || x.question || x.query || x.text || "").filter(Boolean);
}
function scopeText(scope) {
  if (!scope) return "";
  if (typeof scope === "string") return scope;
  if (typeof scope === "object") {
    if (scope.role_label || scope.role) {
      return `${scope.role_label || scope.role}${scope.tenant_id ? ` · 租户 ${scope.tenant_id}` : ""}`;
    }
    return Object.keys(scope).map((k) => `${k}: ${typeof scope[k] === "object" ? JSON.stringify(scope[k]) : scope[k]}`).join(" · ");
  }
  return String(scope);
}
function FollowLink({ href, label, ctx }) {
  const raw = String(href || "");
  if (/^https?:\/\//i.test(raw)) {
    return /* @__PURE__ */ h("a", { href: raw, target: "_blank", rel: "noopener noreferrer", className: "xs-btn xs-btn--secondary xs-btn--compact" }, label, /* @__PURE__ */ h(Icon, { name: "external", size: 13 }));
  }
  if (!raw || raw.startsWith("javascript:")) return null;
  let target = raw.startsWith("#") ? raw.slice(1) : raw;
  if (!target.startsWith("/")) target = `/${target}`;
  return /* @__PURE__ */ h(
    "a",
    {
      href: `#${target}`,
      className: "xs-btn xs-btn--secondary xs-btn--compact",
      onClick: (e) => {
        e.preventDefault();
        if (ctx && ctx.navigate) ctx.navigate(target);
        else navigateTo(target);
      }
    },
    label,
    /* @__PURE__ */ h(Icon, { name: "arrowRight", size: 13 })
  );
}
function AssistantAnswer({ result, ctx, onFollowUp }) {
  if (!result) return null;
  const r = result.result && typeof result.result === "object" && !result.answer ? result.result : result;
  const answer = r.answer || r.summary || r.text || r.message || r.content || "";
  const defs = normalizeDefs(r.definitions || r.definition || r.notes || r.caliber || r.metrics_definition);
  const table = normalizeTable(r.table || r.data_table || r.rows_table || (r.columns && r.rows ? r : null));
  const links = normalizeLinks(r.links || r.actions || r.references);
  const followUps = normalizeFollowUps(r.follow_ups || r.follow_ups_questions || r.followup_questions || r.follow_up_questions || r.followups || r.suggestions || r.next_questions);
  const notice = r.notice || r.denied_reason || r.no_data_reason || (r.permission_denied ? "当前账号无权查看该数据。" : r.no_data ? "权限范围内没有匹配的数据。" : "");
  const clarify = r.clarification || r.clarify_question || r.clarification_question || "";
  const mode = r.mode || r.engine || result.mode || "";
  const trace = r.trace_id || result.trace_id || "";
  const scope = r.scope || r.permission_scope || "";
  const win = r.time_window || r.window || r.time_range || "";
  return /* @__PURE__ */ h("div", { className: "xs-assistant__result", "aria-live": "polite" }, /* @__PURE__ */ h("div", { className: "xs-assistant__result-head" }, /* @__PURE__ */ h(Icon, { name: "bot", size: 16 }), /* @__PURE__ */ h("span", { className: "xs-small xs-strong" }, "数据助手"), mode ? /* @__PURE__ */ h("span", { className: "xs-tag" }, "模式 ", mode) : null, scope ? /* @__PURE__ */ h("span", { className: "xs-tag" }, "范围 ", scopeText(scope)) : null, win ? /* @__PURE__ */ h("span", { className: "xs-tag" }, "时间窗 ", typeof win === "string" ? win : JSON.stringify(win)) : null), notice && !answer ? /* @__PURE__ */ h(Notice, { tone: "warning" }, notice) : null, clarify ? /* @__PURE__ */ h(Notice, { tone: "info", title: "需要先澄清" }, clarify) : null, answer ? /* @__PURE__ */ h("div", { className: "xs-assistant__answer" }, answer) : null, defs.length ? /* @__PURE__ */ h("div", { className: "xs-assistant__defs" }, defs.map((d, i) => /* @__PURE__ */ h("div", { key: i }, d.label ? /* @__PURE__ */ h("strong", null, d.label, "：") : null, /* @__PURE__ */ h("span", null, typeof d.text === "string" ? d.text : JSON.stringify(d.text))))) : null, table ? /* @__PURE__ */ h("div", { className: "xs-table-wrap xs-assistant__table", role: "region", "aria-label": "助手查询结果表格", tabIndex: 0 }, /* @__PURE__ */ h("table", { className: "xs-table xs-table--compact" }, /* @__PURE__ */ h("thead", null, /* @__PURE__ */ h("tr", null, table.columns.map((c, i) => /* @__PURE__ */ h("th", { key: i, scope: "col" }, c.label)))), /* @__PURE__ */ h("tbody", null, table.rows.map((row, ri) => /* @__PURE__ */ h("tr", { key: ri }, row.map((cell, ci) => /* @__PURE__ */ h("td", { key: ci }, cell === null || cell === void 0 || cell === "" ? "—" : typeof cell === "object" ? JSON.stringify(cell) : String(cell)))))))) : null, links.length ? /* @__PURE__ */ h("div", { className: "xs-assistant__links" }, links.map((l, i) => /* @__PURE__ */ h(FollowLink, { key: i, href: l.href, label: l.label, ctx }))) : null, followUps.length && onFollowUp ? /* @__PURE__ */ h("div", null, /* @__PURE__ */ h("div", { className: "xs-small xs-muted", style: { marginBottom: 4 } }, "可以继续问"), /* @__PURE__ */ h("div", { className: "xs-assistant__chips" }, followUps.map((q, i) => /* @__PURE__ */ h("button", { key: i, type: "button", className: "xs-chip", onClick: () => onFollowUp(q) }, /* @__PURE__ */ h(Icon, { name: "sparkle", size: 12 }), q)))) : null, /* @__PURE__ */ h("div", { className: "xs-assistant__foot" }, /* @__PURE__ */ h("span", null, "只读查询 · 不执行写操作"), trace ? /* @__PURE__ */ h("span", null, "trace ", trace) : null));
}
function AssistantPanel({ ctx, seed, autoFocus = false, onClose, heading }) {
  const [query, setQuery] = (0, import_react4.useState)("");
  const [loading, setLoading] = (0, import_react4.useState)(false);
  const [error, setError] = (0, import_react4.useState)(null);
  const [result, setResult] = (0, import_react4.useState)(null);
  const taRef = (0, import_react4.useRef)(null);
  const seq = (0, import_react4.useRef)(0);
  (0, import_react4.useEffect)(() => {
    if (seed !== void 0 && seed !== null && seed !== "") {
      setQuery(String(seed));
      if (autoFocus) window.setTimeout(() => taRef.current && taRef.current.focus(), 60);
    }
  }, [seed, autoFocus]);
  const ask = async (text) => {
    const q = String(text !== void 0 ? text : query).trim();
    if (!q) {
      setError({ _local: true, message: "请输入要查询的问题，例如“本月新增了多少客户？”" });
      return;
    }
    const my = ++seq.current;
    setLoading(true);
    setError(null);
    try {
      const data = await api.assistantQuery(q);
      if (my === seq.current) setResult(data || {});
    } catch (e) {
      if (my === seq.current) {
        setError(e);
        setResult(null);
      }
    } finally {
      if (my === seq.current) setLoading(false);
    }
  };
  const submit = (e) => {
    if (e) e.preventDefault();
    ask();
  };
  return /* @__PURE__ */ h("div", { className: "xs-assistant" }, heading ? /* @__PURE__ */ h("div", { className: "xs-row xs-row--between" }, /* @__PURE__ */ h("div", { className: "xs-aside__title" }, /* @__PURE__ */ h(Icon, { name: "bot", size: 16 }), heading), onClose ? /* @__PURE__ */ h(IconButton, { icon: "close", label: "关闭数据助手", onClick: onClose }) : null) : null, /* @__PURE__ */ h("div", { className: "xs-assistant__chips", "aria-label": "快捷问题" }, ASSISTANT_CHIPS.map((c) => /* @__PURE__ */ h("button", { key: c.label, type: "button", className: "xs-chip", onClick: () => {
    setQuery(c.query);
    ask(c.query);
  }, disabled: loading }, c.label))), /* @__PURE__ */ h("form", { className: "xs-assistant__form", onSubmit: submit }, /* @__PURE__ */ h("label", { className: "xs-sr-only", htmlFor: "xs-assistant-input" }, "向数据助手提问"), /* @__PURE__ */ h("div", { className: "xs-assistant__input-row" }, /* @__PURE__ */ h(
    "textarea",
    {
      id: "xs-assistant-input",
      ref: taRef,
      className: "xs-textarea",
      rows: 2,
      placeholder: "问一个只读数据问题，例如：哪些方案等我确认？",
      value: query,
      onChange: (e) => setQuery(e.target.value),
      onKeyDown: (e) => {
        if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
          e.preventDefault();
          ask();
        }
      }
    }
  ), /* @__PURE__ */ h(Button, { variant: "primary", type: "submit", icon: "send", loading, disabled: loading }, "提问")), /* @__PURE__ */ h("div", { className: "xs-small xs-tertiary" }, "按 Ctrl/⌘ + Enter 发送。助手只读，不会创建、修改或删除任何数据；无权限与无数据会分别说明。")), error ? error._local ? /* @__PURE__ */ h(Notice, { tone: "warning" }, error.message) : /* @__PURE__ */ h(ErrorState, { error, title: "查询失败", compact: true, onRetry: () => ask() }) : null, loading && !result ? /* @__PURE__ */ h("div", { className: "xs-row xs-small xs-muted", role: "status", "aria-live": "polite" }, /* @__PURE__ */ h(Spinner, { size: 14 }), " 正在按当前账号权限查询…") : null, result ? /* @__PURE__ */ h(
    AssistantAnswer,
    {
      result,
      ctx,
      onFollowUp: (q) => {
        setQuery(q);
        ask(q);
      }
    }
  ) : null);
}

// plugins/xiaosu-workbench/client/src/pages/HomePage.jsx
var import_react5 = require("react");
var KPI_ICONS = ["users", "file", "layers", "database", "chart", "clock"];
function pickOne() {
  for (let i = 0; i < arguments.length; i += 1) {
    const v = arguments[i];
    if (v !== void 0 && v !== null && v !== "") return v;
  }
  return "";
}
function dateLong(d) {
  const now = d instanceof Date ? d : /* @__PURE__ */ new Date();
  const weekdays = ["星期日", "星期一", "星期二", "星期三", "星期四", "星期五", "星期六"];
  return `${now.getFullYear()} 年 ${now.getMonth() + 1} 月 ${now.getDate()} 日 · ${weekdays[now.getDay()]}`;
}
function greeting() {
  const hh = (/* @__PURE__ */ new Date()).getHours();
  if (hh < 6) return "夜深了";
  if (hh < 12) return "上午好";
  if (hh < 14) return "中午好";
  if (hh < 18) return "下午好";
  return "晚上好";
}
function normalizeKpis(data, isAdmin) {
  const raw = data && (data.kpis || data.kpi || data.metrics);
  const metaAll = data && (data.kpi_meta || data.kpi_meta_map || data.kpiMeta) || {};
  const getMeta = (key, label) => {
    if (!metaAll) return {};
    if (typeof metaAll === "object" && !Array.isArray(metaAll)) {
      return metaAll[key] || label && metaAll[label] || {};
    }
    return {};
  };
  if (raw && !Array.isArray(raw) && typeof raw === "object" && ("customers_total" in raw || "active_requirements" in raw || "delivered_this_month_schemes" in raw)) {
    const defs = [
      {
        key: "customers_total",
        label: "客户总数",
        icon: "users",
        sub: `本月新增 ${fmtNumber(raw.customers_new_this_month ?? 0)} · 待处理跟进 ${fmtNumber(raw.followups_pending ?? 0)}`,
        drill: "/customers"
      },
      {
        key: "active_requirements",
        label: "进行中需求",
        icon: "file",
        sub: `生成中 ${fmtNumber(raw.generating_tasks ?? 0)} · 待我确认 ${fmtNumber(raw.awaiting_my_confirmation ?? 0)}`,
        drill: "/requirements?status=active"
      },
      {
        key: "delivered_this_month_schemes",
        label: "本周期方案",
        icon: "layers",
        sub: `本月已交付（封存）方案 ${fmtNumber(raw.delivered_this_month_schemes ?? 0)} 个`,
        drill: "/requirements?status=delivered"
      },
      {
        key: "published_products",
        label: "已发布产品",
        icon: "database",
        sub: `待审核产品 ${fmtNumber(raw.pending_products ?? 0)} · 90 天内到期认证 ${fmtNumber(raw.expiring_certifications_90d ?? 0)}`,
        drill: "/master-data?tab=products&status=published"
      },
      {
        key: "valid_property_values",
        label: "有效物性表",
        icon: "chart",
        sub: `已发布且有效期内 · 待审物性 ${fmtNumber(raw.pending_property_reviews ?? 0)} · 数据完整度 ${fmtNumber(raw.data_completeness_pct ?? 0)}%`,
        drill: "/master-data?tab=property&status=published"
      },
      {
        key: "scheduled_jobs_total",
        label: "定时任务",
        icon: "clock",
        sub: `告警 ${fmtNumber(raw.scheduled_jobs_warning ?? 0)} 个（失败/警告/超时）· 含停用任务`,
        drill: isAdmin ? "/settings?tab=schedules" : ""
      }
    ];
    return defs.filter((d) => Object.prototype.hasOwnProperty.call(raw, d.key)).map((d) => {
      const meta = getMeta(d.key) || {};
      return {
        ...d,
        // 首页六项指标沿用产品约定名称（本周期方案/有效物性表/定时任务），口径说明取服务端 kpi_meta。
        label: d.label,
        value: raw[d.key],
        definition: meta.definition || "",
        window: meta.time_window || meta.window || "",
        scope: meta.scope_note || meta.scope || "",
        updatedAt: data && data.generated_at,
        error: ""
      };
    });
  }
  let entries = [];
  if (Array.isArray(raw)) {
    entries = raw.map((it, i) => {
      const obj = it && typeof it === "object" ? it : { value: it };
      return { key: obj.key || obj.id || obj.code || `kpi-${i}`, ...obj };
    });
  } else if (raw && typeof raw === "object") {
    entries = Object.keys(raw).map((k) => {
      const v = raw[k];
      if (v && typeof v === "object" && !Array.isArray(v)) return { key: k, ...v };
      return { key: k, value: v };
    });
  }
  const labelFor = (key) => {
    const s = String(key).toLowerCase();
    if (/customer/.test(s)) return "客户总数";
    if (/ongoing|active_require|requirement.*(active|ongoing)|进行中/.test(s)) return "进行中需求";
    if (/scheme/.test(s)) return "本周期方案";
    if (/product/.test(s)) return "已发布产品";
    if (/propert/.test(s)) return "有效物性表";
    if (/schedule|task|job/.test(s)) return "定时任务";
    return key;
  };
  const list = entries.map((e, i) => {
    const meta = getMeta(e.key, e.label) || {};
    const label = e.label || e.name || e.title || meta.label || meta.name || labelFor(e.key);
    let value = e.value;
    let extra = {};
    if (value && typeof value === "object" && !Array.isArray(value)) {
      extra = value;
      value = value.value !== void 0 ? value.value : value.count;
    }
    return {
      key: e.key || `kpi-${i}`,
      label,
      value,
      sub: pickOne(e.sub, e.subcaption, e.subtitle, e.caption, e.note, meta.sub, meta.subcaption, meta.subtitle, meta.caption, extra.sub, extra.subcaption, extra.caption),
      definition: pickOne(e.definition, e.def, e.description, meta.definition, meta.def, meta.description, extra.definition),
      window: pickOne(e.window, e.time_window, e.time_range, meta.window, meta.time_window, meta.time_range, extra.window, data && data.period, data && data.time_window),
      scope: pickOne(e.scope, e.permission_scope, e.data_scope, meta.scope, meta.permission_scope, meta.data_scope, extra.scope),
      updatedAt: pickOne(e.updated_at, e.as_of, e.generated_at, meta.updated_at, meta.as_of, extra.updated_at, data && data.generated_at),
      drill: pickOne(e.drill, e.drill_to, e.drill_url, e.link, e.href, e.route, e.target, meta.drill, meta.drill_to, meta.drill_url, meta.link, meta.href, extra.drill, extra.link),
      error: e.error || e.failed || extra.error || "",
      icon: KPI_ICONS[i % KPI_ICONS.length],
      tone: e.tone || meta.tone || "default"
    };
  });
  const order = ["客户总数", "进行中需求", "本周期方案", "已发布产品", "有效物性表", "定时任务"];
  list.sort((a, b) => {
    const ia = order.findIndex((x) => a.label.includes(x) || x.includes(a.label));
    const ib = order.findIndex((x) => b.label.includes(x) || x.includes(b.label));
    return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib);
  });
  return list;
}
function kpiTarget(kpi, isAdmin) {
  if (kpi.drill) {
    const d = String(kpi.drill);
    if (/^https?:\/\//i.test(d)) return { external: true, href: d };
    return { href: d.startsWith("#") ? d.slice(1) : d.startsWith("/") ? d : `/${d}` };
  }
  const s = `${kpi.key || ""} ${kpi.label || ""}`.toLowerCase();
  if (/customer|客户/.test(s)) return { href: "/customers" };
  if (/requirement|需求|方案|scheme/.test(s)) return { href: "/requirements" };
  if (/product|产品/.test(s)) return { href: "/master-data?tab=products" };
  if (/propert|物性/.test(s)) return { href: "/master-data?tab=property" };
  if (/schedule|task|job|定时|任务/.test(s)) return isAdmin ? { href: "/settings?tab=schedules" } : null;
  return null;
}
function KpiCard({ kpi, index, loading, error, onRetry, isAdmin }) {
  if (loading) {
    return /* @__PURE__ */ h("div", { className: "xs-kpi", "aria-busy": "true" }, /* @__PURE__ */ h("div", { className: "xs-kpi__top" }, /* @__PURE__ */ h(Skeleton, { width: "45%", height: 14 }), /* @__PURE__ */ h(Skeleton, { width: 32, height: 32, radius: 8 })), /* @__PURE__ */ h(Skeleton, { width: "55%", height: 36, radius: 8 }), /* @__PURE__ */ h(Skeleton, { width: "80%", height: 12 }), /* @__PURE__ */ h(Skeleton, { width: "60%", height: 10 }), /* @__PURE__ */ h("span", { className: "xs-sr-only" }, "指标加载中"));
  }
  if (error || kpi.error) {
    return /* @__PURE__ */ h("div", { className: "xs-kpi" }, /* @__PURE__ */ h("div", { className: "xs-kpi__top" }, /* @__PURE__ */ h("span", { className: "xs-kpi__label" }, kpi.label), /* @__PURE__ */ h("span", { className: "xs-kpi__icon", "aria-hidden": "true" }, /* @__PURE__ */ h(Icon, { name: "alert", size: 16 }))), /* @__PURE__ */ h("div", { className: "xs-kpi__value", style: { fontSize: 18, lineHeight: "28px" } }, "加载失败"), /* @__PURE__ */ h("div", { className: "xs-kpi__error" }, "该指标数据源暂不可用，其余指标不受影响。"), onRetry ? /* @__PURE__ */ h("div", null, /* @__PURE__ */ h(Button, { size: "sm", icon: "refresh", onClick: onRetry }, "重试")) : null);
  }
  const hasValue = kpi.value !== void 0 && kpi.value !== null && kpi.value !== "";
  const display = hasValue ? typeof kpi.value === "number" ? fmtNumber(kpi.value) : String(kpi.value) : "无数据";
  const target = kpiTarget(kpi, isAdmin);
  const inner = /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h("div", { className: "xs-kpi__top" }, /* @__PURE__ */ h("span", { className: "xs-kpi__label" }, kpi.label), /* @__PURE__ */ h("span", { className: "xs-kpi__icon", "aria-hidden": "true" }, /* @__PURE__ */ h(Icon, { name: kpi.icon, size: 17 }))), /* @__PURE__ */ h("div", { className: "xs-kpi__value" }, display, hasValue && typeof kpi.value === "number" ? /* @__PURE__ */ h("span", { className: "xs-kpi__unit" }, "项") : null), /* @__PURE__ */ h("div", { className: "xs-kpi__sub" }, kpi.sub || (hasValue ? "点击查看当前口径下的明细" : "当前范围内暂无数据，可在对应模块查看或新建")), /* @__PURE__ */ h("details", { className: "xs-kpi__more", onClick: (e) => e.stopPropagation() }, /* @__PURE__ */ h("summary", null, "口径 · 时间窗 · 范围"), /* @__PURE__ */ h("div", { className: "xs-kpi__more-body" }, /* @__PURE__ */ h("div", null, "口径：", kpi.definition || "按当前账号权限与租户范围统计，详见对应模块列表。"), /* @__PURE__ */ h("div", null, "时间窗：", kpi.window || "—"), /* @__PURE__ */ h("div", null, "范围：", kpi.scope || (isAdmin ? "管理员 · 全租户" : "当前账号数据范围")), /* @__PURE__ */ h("div", null, "读取时间：", kpi.updatedAt ? fmtDateTime(kpi.updatedAt) : "以本次加载时间为准"))));
  if (target && target.external) {
    return /* @__PURE__ */ h("a", { className: "xs-kpi", href: target.href, target: "_blank", rel: "noopener noreferrer", "aria-label": `${kpi.label}：查看明细（新窗口）` }, inner);
  }
  if (target && target.href) {
    return /* @__PURE__ */ h("a", { className: "xs-kpi", href: `#${target.href}`, "aria-label": `${kpi.label}：查看明细` }, inner);
  }
  return /* @__PURE__ */ h("div", { className: "xs-kpi" }, inner);
}
function normProgress(v) {
  const n = Number(v);
  if (v === null || v === void 0 || v === "" || isNaN(n)) return null;
  return n <= 1 && n > 0 ? Math.round(n * 100) : Math.max(0, Math.min(100, Math.round(n)));
}
function RecentRequirements({ items, loading, error, onRetry }) {
  if (loading) return /* @__PURE__ */ h(LoadingBlock, { label: "正在加载最近需求进展", rows: 4 });
  if (error) return /* @__PURE__ */ h(ErrorState, { error, title: "最近需求进展加载失败", onRetry, compact: true });
  if (!items.length) {
    return /* @__PURE__ */ h(
      EmptyState2,
      {
        icon: "file",
        title: "暂无需求进展",
        description: "还没有可见的需求记录。可以新增需求，上传图片或描述工况，助手会引导澄清。",
        action: /* @__PURE__ */ h("a", { className: "xs-btn xs-btn--primary", href: "#/requirements?new=1" }, /* @__PURE__ */ h(Icon, { name: "plus", size: 16 }), /* @__PURE__ */ h("span", { className: "xs-btn__label" }, "新增需求")),
        compact: true
      }
    );
  }
  return /* @__PURE__ */ h("div", { className: "xs-requirement-progress" }, items.slice(0, 5).map((r) => {
    const st = statusInfo(REQ_STATUS, r.status, r.status_label);
    const progress = normProgress(r.progress);
    const tone = r.status === "failed" ? "danger" : r.status === "needs_evidence" ? "warning" : r.status === "delivered" ? "success" : "info";
    const rid = r.id || r.requirement_id;
    const schemeId = r.latest_scheme_id || r.current_scheme_id || r.scheme_id;
    const blocker = pickOne(r.blocker, r.block_reason, r.blocked_reason, r.blocking_reason);
    return /* @__PURE__ */ h("div", { className: "xs-req-row", key: rid || r.code || r.title }, /* @__PURE__ */ h("div", { className: "xs-req-row__main" }, /* @__PURE__ */ h("div", { className: "xs-req-row__title" }, rid ? /* @__PURE__ */ h("a", { href: `#/requirements/${rid}` }, r.title || r.code || "未命名需求") : r.title || "未命名需求"), /* @__PURE__ */ h("div", { className: "xs-req-row__meta" }, r.code ? /* @__PURE__ */ h("span", { className: "xs-mono" }, r.code) : null, r.customer_name ? /* @__PURE__ */ h("span", null, /* @__PURE__ */ h(Icon, { name: "users", size: 12 }), " ", r.customer_name) : null, r.current_version ? /* @__PURE__ */ h("span", { className: "xs-tag" }, r.current_version) : null, /* @__PURE__ */ h("span", null, fmtRelative(r.updated_at || r.updated)), r.owner_name ? /* @__PURE__ */ h("span", null, "负责人 ", r.owner_name) : null), blocker ? /* @__PURE__ */ h("div", { className: "xs-req-row__meta", style: { color: "var(--xs-color-warning)" } }, /* @__PURE__ */ h(Icon, { name: "alert", size: 12 }), " 阻塞：", blocker) : null, progress !== null ? /* @__PURE__ */ h("div", { className: "xs-req-row__progress" }, /* @__PURE__ */ h(Progress, { value: progress, tone, label: "阶段进度" })) : null), /* @__PURE__ */ h("div", { className: "xs-req-row__side" }, /* @__PURE__ */ h(StatusBadge, { map: REQ_STATUS, status: r.status, fallback: r.status_label || st.label }), schemeId ? /* @__PURE__ */ h("a", { className: "xs-small", href: `#/requirements/${rid}/solutions/${schemeId}` }, "查看方案 ", /* @__PURE__ */ h(Icon, { name: "arrowRight", size: 12 })) : rid ? /* @__PURE__ */ h("a", { className: "xs-small", href: `#/requirements/${rid}` }, "查看需求 ", /* @__PURE__ */ h(Icon, { name: "arrowRight", size: 12 })) : null));
  }));
}
function TaskLogs({ items, loading, error, onRetry }) {
  if (loading) return /* @__PURE__ */ h(LoadingBlock, { label: "正在加载任务日志", rows: 3 });
  if (error) return /* @__PURE__ */ h(ErrorState, { error, title: "任务日志加载失败", onRetry, compact: true });
  if (!items.length) {
    return /* @__PURE__ */ h(EmptyState2, { icon: "clock", title: "暂无任务日志", description: "定时任务或手工触发的任务运行后，会在这里展示状态与耗时。", compact: true });
  }
  return /* @__PURE__ */ h(TableWrap, { label: "最新任务日志" }, /* @__PURE__ */ h("thead", null, /* @__PURE__ */ h("tr", null, /* @__PURE__ */ h(Th, null, "任务"), /* @__PURE__ */ h(Th, null, "状态"), /* @__PURE__ */ h(Th, null, "开始 / 耗时"), /* @__PURE__ */ h(Th, null, "摘要"), /* @__PURE__ */ h(Th, null, "重试"))), /* @__PURE__ */ h("tbody", null, items.slice(0, 6).map((t, i) => {
    const st = statusInfo(TASK_STATUS, t.status, t.status_label);
    const start = t.started_at || t.start_time || t.started || t.created_at;
    const end = t.finished_at || t.end_time || t.finished;
    let dur = t.duration_ms;
    if (dur === void 0 || dur === null) {
      if (t.duration_s !== void 0 && t.duration_s !== null) dur = Number(t.duration_s) * 1e3;
      else if (start && end) dur = new Date(end).getTime() - new Date(start).getTime();
    }
    const attempts = t.attempts !== void 0 ? t.attempts : t.attempt !== void 0 ? t.attempt : t.retry_count !== void 0 ? t.retry_count : t.retries;
    return /* @__PURE__ */ h("tr", { key: t.id || `${t.name}-${i}` }, /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("div", { className: "xs-table__cell--strong" }, t.name || t.task_name || t.job_name || t.title || "任务"), /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, start ? fmtDateTime(start) : "—")), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h(StatusBadge, { map: TASK_STATUS, status: t.status, fallback: t.status_label || st.label })), /* @__PURE__ */ h("td", { className: "xs-nowrap" }, /* @__PURE__ */ h("div", null, fmtDateTime(start)), /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, dur !== void 0 && dur !== null ? fmtElapsed(dur) : "—")), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("div", { className: "xs-small", style: { maxWidth: 260 } }, t.summary || t.message || t.last_error || "—")), /* @__PURE__ */ h("td", { className: "xs-table__num" }, attempts !== void 0 && attempts !== null ? attempts : "—"));
  })));
}
function HomePage({ ctx }) {
  const { me, can, isAdmin } = ctx;
  const dash = useResource(() => api.dashboard(), [ctx.pageNonce]);
  const data = dash.data || {};
  const loading = dash.loading && !dash.data;
  const kpis = (0, import_react5.useMemo)(() => normalizeKpis(data, isAdmin), [data, isAdmin]);
  const recent = (0, import_react5.useMemo)(
    () => listOf(data.recent_requirements || data.requirements_recent || data.recent_requirement_progress || data.recent_progress || data.recent_requirements_progress || data.requirements),
    [data]
  );
  const tasks = (0, import_react5.useMemo)(() => listOf(data.recent_tasks || data.latest_tasks || data.task_logs || data.tasks), [data]);
  const canWriteReq = can("requirements.write");
  const canWriteCustomer = can("customers.write");
  const canImport = can("imports.write") || can("master_data.write");
  const canKnowledge = can("knowledge.write") || can("knowledge.publish");
  const canUploadKnowledge = can("knowledge.write");
  const canContinue = can("requirements.read");
  const quick = [];
  if (canWriteReq) quick.push({ label: "＋ 新增需求", icon: "plus", primary: true, href: "/requirements?new=1" });
  if (canWriteCustomer) quick.push({ label: "新增客户", icon: "users", href: "/customers/new" });
  if (canImport) quick.push({ label: "导入物性表", icon: "upload", href: "/master-data?tab=property&import=1" });
  if (canKnowledge) quick.push({ label: "同步知识库", icon: "refresh", href: "/knowledge?tab=documents&sync=1" });
  if (isAdmin) quick.push({ label: "查看任务日志", icon: "clock", href: "/settings?tab=schedules" });
  if (canUploadKnowledge) quick.push({ label: "新建知识文档", icon: "book", href: "/knowledge?upload=1" });
  if (canContinue) quick.push({ label: "继续澄清", icon: "message", href: "/requirements?status=clarifying" });
  if (!quick.length) quick.push({ label: "浏览需求", icon: "file", href: "/requirements" });
  const userTitle = me ? me.title || me.role_label || "" : "";
  return /* @__PURE__ */ h("div", { className: "xs-stack" }, /* @__PURE__ */ h("section", { className: "xs-home-hero", "aria-labelledby": "xs-home-greeting" }, /* @__PURE__ */ h("div", null, /* @__PURE__ */ h("div", { className: "xs-eyebrow" }, "工作台总览"), /* @__PURE__ */ h("h1", { className: "xs-home-hero__title", id: "xs-home-greeting" }, greeting(), "，", me ? me.name : "用户"), /* @__PURE__ */ h("div", { className: "xs-home-hero__meta" }, userTitle ? /* @__PURE__ */ h("span", null, userTitle) : null, /* @__PURE__ */ h("span", { className: "xs-dot" }, dateLong(/* @__PURE__ */ new Date())), me && (me.tenant_name || me.tenant) ? /* @__PURE__ */ h("span", { className: "xs-dot" }, "租户：", me.tenant_name || me.tenant) : null, /* @__PURE__ */ h("span", { className: "xs-dot" }, "数据读取于 ", fmtDateTime(/* @__PURE__ */ new Date())))), /* @__PURE__ */ h("div", { className: "xs-row" }, ctx.demo ? /* @__PURE__ */ h(Badge, { tone: "warning", icon: "alert" }, "演示数据 · 非生产配方") : null)), /* @__PURE__ */ h("section", { "aria-label": "快捷操作" }, /* @__PURE__ */ h("div", { className: "xs-quick-actions" }, quick.map(
    (q) => q.primary ? /* @__PURE__ */ h("a", { className: "xs-btn xs-btn--primary", href: `#${q.href}`, key: q.label }, /* @__PURE__ */ h(Icon, { name: q.icon, size: 16 }), /* @__PURE__ */ h("span", { className: "xs-btn__label" }, q.label)) : /* @__PURE__ */ h("a", { className: "xs-btn xs-btn--secondary", href: `#${q.href}`, key: q.label, title: `前往：${q.label}` }, /* @__PURE__ */ h(Icon, { name: q.icon, size: 16 }), /* @__PURE__ */ h("span", { className: "xs-btn__label" }, q.label))
  ), !isAdmin && canContinue ? /* @__PURE__ */ h("span", { className: "xs-small xs-muted", title: "任务日志在系统配置中查看，需要管理员权限" }, /* @__PURE__ */ h(Icon, { name: "lock", size: 12 }), " 任务日志需管理员权限") : null)), /* @__PURE__ */ h("section", { "aria-labelledby": "xs-kpi-heading" }, /* @__PURE__ */ h("div", { className: "xs-section-title" }, /* @__PURE__ */ h("div", null, /* @__PURE__ */ h("h2", { id: "xs-kpi-heading" }, "关键指标"), /* @__PURE__ */ h("p", null, "每项均标注统计口径、时间窗与数据范围；加载失败只降级对应卡片。")), dash.error ? /* @__PURE__ */ h(Button, { size: "sm", icon: "refresh", onClick: dash.reload }, "重新加载全部") : null), dash.error && !dash.data ? /* @__PURE__ */ h(ErrorState, { error: dash.error, title: "首页指标加载失败", onRetry: dash.reload }) : /* @__PURE__ */ h("div", { className: "xs-kpi-grid" }, (loading && !kpis.length ? Array.from({ length: 6 }).map((_, i) => ({ key: `sk-${i}` })) : kpis).map((k, i) => /* @__PURE__ */ h(
    KpiCard,
    {
      key: k.key || i,
      kpi: k,
      index: i,
      loading,
      error: dash.error && !dash.data,
      onRetry: dash.reload,
      isAdmin
    }
  )), !loading && !kpis.length && !dash.error ? /* @__PURE__ */ h("div", { style: { gridColumn: "1 / -1" } }, /* @__PURE__ */ h(EmptyState2, { icon: "chart", title: "暂无指标数据", description: "服务端尚未返回指标。请稍后重试，或确认种子数据与服务状态。", action: /* @__PURE__ */ h(Button, { icon: "refresh", onClick: dash.reload }, "重新加载"), compact: true })) : null)), /* @__PURE__ */ h("div", { className: "xs-home-grid" }, /* @__PURE__ */ h(
    Card,
    {
      title: "最近需求进展",
      subtitle: "最近更新的 5 条需求 · 显示阶段、进度、阻塞原因与负责人",
      actions: /* @__PURE__ */ h("a", { className: "xs-btn xs-btn--ghost xs-btn--compact", href: "#/requirements" }, "查看全部 ", /* @__PURE__ */ h(Icon, { name: "arrowRight", size: 14 }))
    },
    /* @__PURE__ */ h(RecentRequirements, { items: recent, loading: loading && !dash.data, error: !dash.data ? dash.error : null, onRetry: dash.reload })
  ), /* @__PURE__ */ h("div", { className: "xs-col xs-col--loose" }, /* @__PURE__ */ h(
    Card,
    {
      title: "最新任务日志",
      subtitle: "定时任务与后台作业的最近运行记录（只读）",
      actions: isAdmin ? /* @__PURE__ */ h("a", { className: "xs-btn xs-btn--ghost xs-btn--compact", href: "#/settings?tab=schedules" }, "查看全部 ", /* @__PURE__ */ h(Icon, { name: "arrowRight", size: 14 })) : null
    },
    /* @__PURE__ */ h(TaskLogs, { items: tasks, loading: loading && !dash.data, error: !dash.data ? dash.error : null, onRetry: dash.reload })
  ), /* @__PURE__ */ h(
    Card,
    {
      title: /* @__PURE__ */ h("span", { className: "xs-row xs-row--tight" }, /* @__PURE__ */ h(Icon, { name: "bot", size: 18 }), " 数据助手"),
      subtitle: "只读查询：回答附带统计口径、时间窗、表格与记录链接，不会修改任何数据"
    },
    /* @__PURE__ */ h(AssistantPanel, { ctx, autoFocus: false })
  ))), ctx.demo ? /* @__PURE__ */ h(Notice, { tone: "warning", title: "演示数据声明" }, "当前工作台展示演示数据，不构成生产配方、报价或合规结论。方案中的匹配度、可信度、成本区间不是成功率或报价保证；正式使用须由授权人员复核并完成试模/量产验证。") : null);
}

// plugins/xiaosu-workbench/client/src/pages/CustomersPage.jsx
var import_react6 = require("react");
var CUSTOMER_STATUS = {
  active: { label: "活跃", tone: "success" },
  draft: { label: "草稿", tone: "neutral" },
  archived: { label: "已归档", tone: "neutral" },
  merged: { label: "已合并", tone: "neutral" }
};
var FOLLOWUP_STATUS = {
  recorded: { label: "已记录", tone: "neutral" },
  pending: { label: "待跟进", tone: "warning" },
  done: { label: "已完成", tone: "success" }
};
var CHANNELS = [
  ["phone", "电话"],
  ["wechat", "微信"],
  ["email", "邮件"],
  ["meeting", "会议"],
  ["visit", "拜访"],
  ["onsite", "现场"],
  ["other", "其他"]
];
var CHANNEL_LABELS = Object.fromEntries(CHANNELS);
var CONF_TONE = { high: "success", medium: "warning", low: "danger" };
var CONF_LABEL = { high: "高置信", medium: "中置信", low: "低置信" };
var INTAKE_FIELD_LABELS = {
  name: "客户名称",
  uscc: "统一社会信用代码",
  contact_name: "联系人",
  phone: "联系电话",
  email: "邮箱",
  address: "地址",
  industry: "行业",
  region: "地区",
  role: "职位"
};
var PENDING_INTENT_KEY = "xiaosu.customerDraft";
var FORM_DRAFT_KEY = "xiaosu.customerFormDraft";
function readLS(key, fallback) {
  try {
    const raw = window.localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch (e) {
    return fallback;
  }
}
function writeLS(key, value) {
  try {
    if (value === null || value === void 0) window.localStorage.removeItem(key);
    else window.localStorage.setItem(key, JSON.stringify(value));
  } catch (e) {
  }
}
function toLocalInput(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  if (isNaN(d.getTime())) return "";
  const p = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
}
function fromLocalInput(v) {
  if (!v) return null;
  const d = new Date(v);
  if (isNaN(d.getTime())) return null;
  return d.toISOString();
}
async function mapLimit(items, limit, fn) {
  const out = new Array(items.length);
  let cursor = 0;
  const workers = Array.from({ length: Math.min(limit, items.length) }, async () => {
    while (cursor < items.length) {
      const idx = cursor;
      cursor += 1;
      try {
        out[idx] = await fn(items[idx], idx);
      } catch (e) {
        out[idx] = null;
      }
    }
  });
  await Promise.all(workers);
  return out;
}
function IntakeAssistant({ ctx, onClose }) {
  const [text, setText] = (0, import_react6.useState)("");
  const [files, setFiles] = (0, import_react6.useState)([]);
  const [busy, setBusy] = (0, import_react6.useState)(false);
  const [progress, setProgress] = (0, import_react6.useState)(0);
  const [error, setError] = (0, import_react6.useState)(null);
  const [result, setResult] = (0, import_react6.useState)(null);
  const [drag, setDrag] = (0, import_react6.useState)(false);
  const inputRef = (0, import_react6.useRef)(null);
  const canWrite = ctx.can("customers.write");
  const addFiles = (list) => {
    const arr = Array.from(list || []).filter(Boolean);
    if (!arr.length) return;
    const ok = [];
    const rejected = [];
    arr.forEach((f) => {
      const ext = (f.name.split(".").pop() || "").toLowerCase();
      if (["jpg", "jpeg", "png", "webp", "txt", "csv", "pdf", "docx", "xlsx", "xls"].includes(ext)) ok.push(f);
      else rejected.push(f.name);
    });
    setFiles((prev) => [...prev, ...ok].slice(0, 10));
    if (rejected.length) setError({ _local: true, message: `不支持的文件类型：${rejected.join("、")}；支持 jpg/png/webp、txt/csv、pdf/docx/xlsx/xls` });
    else if (ok.length) setError(null);
  };
  const submit = async () => {
    if (busy) return;
    if (!text.trim() && !files.length) {
      setError({ _local: true, message: "请粘贴聊天记录/名片文字，或上传截图/文件" });
      return;
    }
    setBusy(true);
    setError(null);
    setProgress(0);
    try {
      const res = await api.customerDraft({ text: text.trim() }, files, (p) => setProgress(p));
      setResult(res || {});
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
      setProgress(0);
    }
  };
  const openPrefill = () => {
    if (!result) return;
    const fields2 = result.fields || {};
    const preview = result.preview || {};
    const val = (k) => {
      const f = fields2[k];
      if (f && typeof f === "object") return f.value || "";
      return f || "";
    };
    const contactName = val("contact_name");
    const phone = val("phone");
    const email = val("email");
    let contacts = Array.isArray(preview.contacts) ? preview.contacts.filter(Boolean) : [];
    if (!contacts.length && (contactName || phone || email)) {
      contacts = [{ name: contactName, role: "", phone, email, is_primary: true }];
    }
    contacts = contacts.map((c, i) => ({ name: c.name || "", role: c.role || "", phone: c.phone || "", email: c.email || "", is_primary: i === 0 }));
    const address = val("address") || preview.address || "";
    const prefill = {
      name: val("name") || preview.name || "",
      uscc: val("uscc") || preview.uscc || "",
      industry: val("industry") || preview.industry || "",
      region: val("region") || preview.region || "",
      address,
      owner_id: ctx.me ? ctx.me.id : "",
      source: "录入助手",
      notes: address ? `地址：${address}` : "",
      contacts
    };
    writeLS(PENDING_INTENT_KEY, {
      prefill,
      draft_id: result.draft_id || "",
      missing_fields: result.missing_fields || [],
      savedAt: (/* @__PURE__ */ new Date()).toISOString()
    });
    if (onClose) onClose();
    navigateTo("/customers/new");
  };
  if (!canWrite) {
    return /* @__PURE__ */ h("div", { className: "xs-assistant" }, /* @__PURE__ */ h(Notice, { tone: "warning", title: "当前角色无客户录入权限" }, "录入助手会生成待确认的客户草稿，需要客户写权限（销售/管理员）。当前账号可以浏览客户与详情；如需录入请联系有权限的同事。"), onClose ? /* @__PURE__ */ h(Button, { onClick: onClose }, "关闭") : null);
  }
  const fields = result ? Object.keys(result.fields || {}) : [];
  const conflicts = result && result.conflicts || [];
  const missing = result && result.missing_fields || [];
  const warnings = result && result.warnings || [];
  const attachments = result && result.attachments || [];
  return /* @__PURE__ */ h("div", { className: "xs-assistant" }, /* @__PURE__ */ h("div", { className: "xs-aside__desc" }, "粘贴聊天记录/名片文字，或上传截图、文本、PDF 等。助手只生成", /* @__PURE__ */ h("strong", null, "待确认草稿"), "，不会直接写入客户档案；请核对后再创建。"), /* @__PURE__ */ h("label", { className: "xs-sr-only", htmlFor: "xs-intake-text" }, "客户录入文字"), /* @__PURE__ */ h(
    Textarea,
    {
      id: "xs-intake-text",
      rows: 5,
      value: text,
      disabled: busy,
      placeholder: "例如：客户是宁波华翔电子股份有限公司，统一社会信用代码 91330200XXXXXXXXXX，联系人王工 13800001234，做汽车内饰件……",
      onChange: (e) => setText(e.target.value),
      onPaste: (e) => {
        const items = e.clipboardData && e.clipboardData.files || [];
        if (items && items.length) addFiles(items);
      }
    }
  ), /* @__PURE__ */ h(
    "div",
    {
      className: cx("xs-dropzone", drag ? "is-drag" : ""),
      role: "button",
      tabIndex: 0,
      onClick: () => inputRef.current && inputRef.current.click(),
      onKeyDown: (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          inputRef.current && inputRef.current.click();
        }
      },
      onDragOver: (e) => {
        e.preventDefault();
        setDrag(true);
      },
      onDragLeave: () => setDrag(false),
      onDrop: (e) => {
        e.preventDefault();
        setDrag(false);
        addFiles(e.dataTransfer && e.dataTransfer.files);
      }
    },
    /* @__PURE__ */ h(
      "input",
      {
        ref: inputRef,
        type: "file",
        multiple: true,
        accept: ".jpg,.jpeg,.png,.webp,.txt,.csv,.pdf,.docx,.xlsx,.xls",
        onClick: (e) => e.stopPropagation(),
        onChange: (e) => {
          addFiles(e.target.files);
          e.target.value = "";
        },
        "aria-label": "选择截图或文件"
      }
    ),
    /* @__PURE__ */ h("span", { className: "xs-dropzone__title" }, /* @__PURE__ */ h(Icon, { name: "paperclip", size: 15 }), " 上传名片/聊天截图或文件"),
    /* @__PURE__ */ h("span", { className: "xs-dropzone__hint" }, "支持 jpg/png/webp、txt/csv、pdf/docx/xlsx/xls，单次最多 10 个")
  ), files.length ? /* @__PURE__ */ h("div", { className: "xs-files" }, files.map((f, i) => /* @__PURE__ */ h("div", { className: "xs-file", key: `${f.name}-${i}` }, /* @__PURE__ */ h("span", { className: "xs-file__icon" }, /* @__PURE__ */ h(Icon, { name: "file", size: 16 })), /* @__PURE__ */ h("div", { className: "xs-file__main" }, /* @__PURE__ */ h("div", { className: "xs-file__name" }, f.name), /* @__PURE__ */ h("div", { className: "xs-file__meta" }, fmtBytes(f.size))), /* @__PURE__ */ h(Button, { size: "sm", variant: "ghost", icon: "close", "aria-label": `移除 ${f.name}`, onClick: () => setFiles((prev) => prev.filter((_, x) => x !== i)) })))) : null, busy ? /* @__PURE__ */ h("div", null, /* @__PURE__ */ h(Progress, { value: progress, label: "正在上传并识别…", tone: "info" })) : null, error ? error._local ? /* @__PURE__ */ h(Notice, { tone: "warning" }, error.message) : /* @__PURE__ */ h(ErrorState, { error, title: "录入助手识别失败", compact: true, onRetry: submit }) : null, /* @__PURE__ */ h("div", { className: "xs-row" }, /* @__PURE__ */ h(Button, { variant: "primary", icon: "sparkle", loading: busy, disabled: busy, onClick: submit }, "生成客户草稿"), files.length || text ? /* @__PURE__ */ h(
    Button,
    {
      variant: "ghost",
      disabled: busy,
      onClick: () => {
        setText("");
        setFiles([]);
        setResult(null);
        setError(null);
      }
    },
    "清空"
  ) : null), result ? /* @__PURE__ */ h("div", { className: "xs-stack xs-stack--sm", "aria-live": "polite" }, /* @__PURE__ */ h("div", { className: "xs-divider", style: { margin: "4px 0" } }), /* @__PURE__ */ h("div", { className: "xs-row xs-row--between" }, /* @__PURE__ */ h("div", { className: "xs-aside__title" }, /* @__PURE__ */ h(Icon, { name: "checkCircle", size: 16 }), " 识别结果（草稿）"), /* @__PURE__ */ h(Badge, { tone: "warning" }, "未写入客户档案")), fields.length ? /* @__PURE__ */ h("div", { className: "xs-col xs-col--tight" }, fields.map((k) => {
    const f = result.fields[k];
    const value = f && typeof f === "object" ? f.value : f;
    const conf = f && typeof f === "object" ? f.confidence : "";
    const source = f && typeof f === "object" ? f.source : "";
    return /* @__PURE__ */ h("div", { className: "xs-annotation", key: k }, /* @__PURE__ */ h("div", { className: "xs-annotation__meta" }, /* @__PURE__ */ h("span", { className: "xs-strong", style: { color: "var(--xs-color-text-primary)" } }, INTAKE_FIELD_LABELS[k] || k), conf ? /* @__PURE__ */ h(Badge, { tone: CONF_TONE[conf] || "neutral" }, CONF_LABEL[conf] || conf) : null, source ? /* @__PURE__ */ h("span", null, "来源：", source) : null), /* @__PURE__ */ h("div", { style: { overflowWrap: "anywhere" } }, value || "—"));
  })) : /* @__PURE__ */ h(Notice, { tone: "warning" }, "未识别到字段，请补充文字或上传更清晰的图片；也可以直接前往新增页手动填写。"), conflicts.length ? /* @__PURE__ */ h("div", null, /* @__PURE__ */ h("div", { className: "xs-subsection__title" }, /* @__PURE__ */ h(Icon, { name: "alert", size: 14 }), " 冲突字段（需人工确认）"), conflicts.map((c, i) => /* @__PURE__ */ h(Notice, { tone: "warning", key: i, title: `${INTAKE_FIELD_LABELS[c.field] || c.field}：存在多个候选值` }, /* @__PURE__ */ h("div", null, (c.values || []).map((v, vi) => /* @__PURE__ */ h("div", { key: vi }, "· ", v.value, " ", /* @__PURE__ */ h("span", { className: "xs-small xs-muted" }, "（", CONF_LABEL[v.confidence] || v.confidence || "", v.source ? ` · ${v.source}` : "", "）")))), /* @__PURE__ */ h("div", { className: "xs-small xs-muted", style: { marginTop: 4 } }, "请在新增加载页选择正确值，助手不会自动决定。")))) : null, missing.length ? /* @__PURE__ */ h("div", { className: "xs-small" }, /* @__PURE__ */ h("span", { className: "xs-strong" }, "缺失/待补充："), missing.map((m) => INTAKE_FIELD_LABELS[m] || m).join("、")) : null, warnings.length ? /* @__PURE__ */ h("div", null, warnings.map((w, i) => /* @__PURE__ */ h("div", { className: "xs-small xs-muted", key: i, style: { display: "flex", gap: 6, alignItems: "flex-start" } }, /* @__PURE__ */ h(Icon, { name: "alert", size: 13, style: { marginTop: 2, flex: "0 0 auto", color: "var(--xs-color-warning)" } }), /* @__PURE__ */ h("span", null, typeof w === "string" ? w : JSON.stringify(w))))) : null, attachments.length ? /* @__PURE__ */ h("div", null, /* @__PURE__ */ h("div", { className: "xs-subsection__title" }, "附件识别情况"), /* @__PURE__ */ h("div", { className: "xs-files" }, attachments.map((a, i) => /* @__PURE__ */ h("div", { className: "xs-file", key: a.id || i }, a.content_url && (a.mime || "").startsWith("image/") ? /* @__PURE__ */ h("img", { className: "xs-file__thumb", src: apiUrl(a.content_url), alt: `上传的参考图 ${a.original_name || ""}` }) : /* @__PURE__ */ h("span", { className: "xs-file__icon" }, /* @__PURE__ */ h(Icon, { name: "file", size: 16 })), /* @__PURE__ */ h("div", { className: "xs-file__main" }, /* @__PURE__ */ h("div", { className: "xs-file__name" }, a.original_name || a.name || "附件"), /* @__PURE__ */ h("div", { className: "xs-file__meta" }, /* @__PURE__ */ h(Badge, { tone: a.parse_status === "error" ? "danger" : a.parse_status === "parsed_with_warnings" ? "warning" : "success" }, a.parse_status || "已解析"), a.parse_error ? /* @__PURE__ */ h("span", null, a.parse_error) : null)))))) : null, result.raw_text ? /* @__PURE__ */ h("details", { className: "xs-candidate__details" }, /* @__PURE__ */ h("summary", null, "查看解析原文 / OCR 文本"), /* @__PURE__ */ h("div", { className: "xs-pre", style: { marginTop: 8 } }, result.raw_text)) : null, result.disclaimer ? /* @__PURE__ */ h("p", { className: "xs-small xs-tertiary" }, result.disclaimer) : null, /* @__PURE__ */ h("div", { className: "xs-row" }, /* @__PURE__ */ h(Button, { variant: "primary", icon: "user", onClick: openPrefill }, "打开新增客户页并预填"), /* @__PURE__ */ h(
    Button,
    {
      onClick: () => {
        setResult(null);
        setError(null);
      }
    },
    "重新识别"
  )), /* @__PURE__ */ h("p", { className: "xs-small xs-muted" }, "下一步：在新增客户页逐项核对/修改后点击“创建客户”，才会写入客户档案与联系人。")) : null);
}
function ArchiveDialog({ ctx, customer, onClose, onDone }) {
  const [reason, setReason] = (0, import_react6.useState)("");
  const [error, setError] = (0, import_react6.useState)(null);
  const [busy, setBusy] = (0, import_react6.useState)(false);
  const submit = async () => {
    if (!reason.trim()) {
      setError({ _local: true, message: "请填写归档原因" });
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const res = await api.archiveCustomer(customer.id, { reason: reason.trim() });
      ctx.toast("success", `客户「${customer.name}」已归档，历史记录保留且只读`);
      if (onDone) onDone(res || {}, "archive");
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };
  return /* @__PURE__ */ h(
    ConfirmDialog,
    {
      open: !!customer,
      title: "归档客户",
      confirmLabel: "确认归档",
      tone: "danger",
      loading: busy,
      onConfirm: submit,
      onClose,
      icon: "archive"
    },
    /* @__PURE__ */ h("p", { className: "xs-confirm__msg" }, "确认归档客户「", customer && customer.name, "」？归档后客户记录变为", /* @__PURE__ */ h("strong", null, "只读"), "，不再出现在默认列表，但历史联系人、跟进与需求方案引用会保留，不会被硬删除。"),
    /* @__PURE__ */ h(Field, { label: "归档原因", htmlFor: "xs-archive-reason", required: true, error: error && error._local ? error.message : "" }, /* @__PURE__ */ h(Textarea, { id: "xs-archive-reason", rows: 3, value: reason, onChange: (e) => setReason(e.target.value), placeholder: "请说明归档原因（将写入审计）", autoFocus: true })),
    error && !error._local ? /* @__PURE__ */ h(Notice, { tone: "danger", title: "归档失败" }, errorText(error), errorMeta(error) ? /* @__PURE__ */ h("div", { className: "xs-small xs-mono" }, errorMeta(error)) : null) : null
  );
}
function MergeDialog({ ctx, customer, onClose, onDone }) {
  const [targets, setTargets] = (0, import_react6.useState)([]);
  const [loading, setLoading] = (0, import_react6.useState)(false);
  const [loadError, setLoadError] = (0, import_react6.useState)(null);
  const [targetId, setTargetId] = (0, import_react6.useState)("");
  const [reason, setReason] = (0, import_react6.useState)("");
  const [error, setError] = (0, import_react6.useState)(null);
  const [busy, setBusy] = (0, import_react6.useState)(false);
  const open = !!customer;
  const load = (0, import_react6.useCallback)(() => {
    setLoading(true);
    setLoadError(null);
    api.customers({ page_size: 100, status: "active" }).then((data) => {
      const arr = listOf(data).filter((c) => c.id !== (customer && customer.id) && ["active", "draft"].includes(c.status));
      setTargets(arr);
    }).catch((e) => setLoadError(e)).finally(() => setLoading(false));
  }, [customer]);
  (0, import_react6.useEffect)(() => {
    if (open) {
      setTargetId("");
      setReason("");
      setError(null);
      load();
    }
  }, [open, load]);
  const submit = async () => {
    if (!targetId) {
      setError({ _local: true, message: "请选择合并目标客户" });
      return;
    }
    if (!reason.trim()) {
      setError({ _local: true, message: "请填写合并原因" });
      return;
    }
    const target = targets.find((t) => t.id === targetId);
    setBusy(true);
    setError(null);
    try {
      const res = await api.mergeCustomer(customer.id, { target_id: targetId, target_customer_id: targetId, reason: reason.trim() });
      ctx.toast("success", `已合并到「${res.name || target && target.name || "目标客户"}」，原客户记录只读保留`);
      if (onDone) onDone(res || {}, "merge");
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };
  return /* @__PURE__ */ h(
    ConfirmDialog,
    {
      open,
      title: "合并客户",
      confirmLabel: "确认合并",
      tone: "danger",
      loading: busy,
      onConfirm: submit,
      onClose,
      icon: "merge"
    },
    /* @__PURE__ */ h("p", { className: "xs-confirm__msg" }, "将被合并方「", customer && customer.name, "」的联系人、跟进记录与需求迁移到目标客户，被合并方保留为", /* @__PURE__ */ h("strong", null, "只读"), "并记录来源。合并后不可撤销，需要管理员权限。"),
    loading ? /* @__PURE__ */ h(LoadingBlock, { label: "正在加载可合并的客户", rows: 2 }) : loadError ? /* @__PURE__ */ h(ErrorState, { error: loadError, compact: true, onRetry: load, title: "目标客户加载失败" }) : /* @__PURE__ */ h(Field, { label: "合并目标客户", htmlFor: "xs-merge-target", required: true, hint: `仅列出有效/草稿状态客户（${targets.length} 个可选）` }, /* @__PURE__ */ h(Select, { id: "xs-merge-target", value: targetId, onChange: (e) => {
      setTargetId(e.target.value);
      setError(null);
    } }, /* @__PURE__ */ h("option", { value: "" }, "请选择目标客户…"), targets.map((t) => /* @__PURE__ */ h("option", { key: t.id, value: t.id }, t.name, "（", t.region || "未填地区", " · ", t.owner_name || "未分配", "）")))),
    /* @__PURE__ */ h(Field, { label: "合并原因", htmlFor: "xs-merge-reason", required: true, error: error && error._local ? error.message : "" }, /* @__PURE__ */ h(Textarea, { id: "xs-merge-reason", rows: 3, value: reason, onChange: (e) => {
      setReason(e.target.value);
      setError(null);
    }, placeholder: "例如：同一集团重复建档，保留主档" })),
    error && !error._local ? /* @__PURE__ */ h(Notice, { tone: "danger", title: "合并失败" }, errorText(error), errorMeta(error) ? /* @__PURE__ */ h("div", { className: "xs-small xs-mono" }, errorMeta(error)) : null) : null
  );
}
function TransferDialog({ ctx, customer, onClose, onDone }) {
  const [ownerId, setOwnerId] = (0, import_react6.useState)("");
  const [region, setRegion] = (0, import_react6.useState)("");
  const [reason, setReason] = (0, import_react6.useState)("");
  const [error, setError] = (0, import_react6.useState)(null);
  const [busy, setBusy] = (0, import_react6.useState)(false);
  const open = !!customer;
  const [users, setUsers] = (0, import_react6.useState)(ctx.users || []);
  (0, import_react6.useEffect)(() => {
    if (ctx.users && ctx.users.length) {
      setUsers(ctx.users);
    } else if (ctx.isAdmin) {
      api.users({ page_size: 100 }).then((d) => setUsers(listOf(d))).catch(() => {
      });
    }
  }, [ctx.users, ctx.isAdmin]);
  (0, import_react6.useEffect)(() => {
    if (open) {
      setOwnerId(customer && customer.owner_id || "");
      setRegion(customer && customer.region || "");
      setReason("");
      setError(null);
    }
  }, [open, customer]);
  const submit = async () => {
    if (!ownerId) {
      setError({ _local: true, message: "请选择新的负责人" });
      return;
    }
    if (!reason.trim()) {
      setError({ _local: true, message: "请填写转移原因" });
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const res = await api.transferCustomer(customer.id, { owner_id: ownerId, region: region.trim() || null, reason: reason.trim() });
      if (res && res.status === "pending") {
        ctx.toast("warning", res && res.message || "转移申请已提交，等待管理员审批");
      } else {
        ctx.toast("success", "已转移客户负责人/区域");
      }
      if (onDone) onDone(res || {}, "transfer");
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };
  const isAdmin = ctx.isAdmin;
  return /* @__PURE__ */ h(
    ConfirmDialog,
    {
      open,
      title: "转移客户归属",
      confirmLabel: isAdmin ? "确认转移" : "提交转移申请",
      tone: "primary",
      loading: busy,
      onConfirm: submit,
      onClose,
      icon: "transfer"
    },
    /* @__PURE__ */ h("p", { className: "xs-confirm__msg" }, isAdmin ? "管理员转移将立即生效，并写入审计。" : "非管理员提交后会生成待审批记录与管理员通知，审批通过前客户归属与权限保持不变。"),
    /* @__PURE__ */ h(Field, { label: "新负责人", htmlFor: "xs-transfer-owner", required: true, hint: !users.length ? "当前环境无法列出用户；仅可保留本人或由管理员在系统配置中调整" : void 0 }, /* @__PURE__ */ h(Select, { id: "xs-transfer-owner", value: ownerId, onChange: (e) => {
      setOwnerId(e.target.value);
      setError(null);
    } }, /* @__PURE__ */ h("option", { value: "" }, "请选择负责人…"), users.length ? users.map((u) => /* @__PURE__ */ h("option", { key: u.id, value: u.id }, u.name, u.role_label || u.role ? `（${u.role_label || ROLE_LABELS[u.role] || u.role}）` : "")) : ctx.me ? /* @__PURE__ */ h("option", { value: ctx.me.id }, ctx.me.name, "（本人）") : null)),
    /* @__PURE__ */ h(Field, { label: "区域", htmlFor: "xs-transfer-region" }, /* @__PURE__ */ h(Input, { id: "xs-transfer-region", value: region, onChange: (e) => setRegion(e.target.value), placeholder: "例如：华东" })),
    /* @__PURE__ */ h(Field, { label: "转移原因", htmlFor: "xs-transfer-reason", required: true, error: error && error._local ? error.message : "" }, /* @__PURE__ */ h(Textarea, { id: "xs-transfer-reason", rows: 3, value: reason, onChange: (e) => {
      setReason(e.target.value);
      setError(null);
    }, placeholder: "请说明转移原因（将写入审计）" })),
    error && !error._local ? /* @__PURE__ */ h(Notice, { tone: "danger", title: "转移失败" }, errorText(error), errorMeta(error) ? /* @__PURE__ */ h("div", { className: "xs-small xs-mono" }, errorMeta(error)) : null) : null
  );
}
function CustomerActionDialogs({ ctx, action, onClose, onDone }) {
  const [archive, setArchive] = (0, import_react6.useState)(null);
  const [merge, setMerge] = (0, import_react6.useState)(null);
  const [transfer, setTransfer] = (0, import_react6.useState)(null);
  (0, import_react6.useEffect)(() => {
    if (!action) return;
    setArchive(action.type === "archive" ? action.customer : null);
    setMerge(action.type === "merge" ? action.customer : null);
    setTransfer(action.type === "transfer" ? action.customer : null);
  }, [action]);
  const finish = (res, type) => {
    setArchive(null);
    setMerge(null);
    setTransfer(null);
    if (onDone) onDone(res, type);
  };
  const close = () => {
    setArchive(null);
    setMerge(null);
    setTransfer(null);
    if (onClose) onClose();
  };
  return /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(ArchiveDialog, { ctx, customer: archive, onClose: close, onDone: finish }), /* @__PURE__ */ h(MergeDialog, { ctx, customer: merge, onClose: close, onDone: finish }), /* @__PURE__ */ h(TransferDialog, { ctx, customer: transfer, onClose: close, onDone: finish }));
}
function filterPending(list) {
  return list.filter((c) => {
    if (c.follow_up_pending !== void 0) return !!c.follow_up_pending;
    if (c.next_follow_up_at !== void 0) return !!c.next_follow_up_at;
    const fups = c.follow_ups || [];
    return fups.some((f) => f.status === "pending");
  });
}
function CustomerListPage({ ctx }) {
  const defaults = (0, import_react6.useMemo)(() => ({ view: "", search: "", industry: "", region: "", owner: "", page: 1, page_size: 20, sort: "-updated_at" }), []);
  const [q, setQuery] = useQueryParams(defaults, ctx.route, "/customers");
  const [searchInput, setSearchInput] = (0, import_react6.useState)(q.search || "");
  const [dlg, setDlg] = (0, import_react6.useState)(null);
  const [intakeOpen, setIntakeOpen] = (0, import_react6.useState)(false);
  const wide = useMedia("(min-width: 1280px)");
  const isAdmin = ctx.isAdmin;
  const canWrite = ctx.can("customers.write");
  const canArchive = ctx.can("customers.archive");
  const canTransfer = ctx.can("customers.transfer");
  const canReq = ctx.can("requirements.write");
  const meId = ctx.me ? ctx.me.id : "";
  (0, import_react6.useEffect)(() => {
    setSearchInput(q.search || "");
  }, [q.search]);
  const load = (0, import_react6.useCallback)(async () => {
    const ownerId = q.view === "mine" ? meId : q.owner;
    const baseParams = {
      search: q.search || void 0,
      industry: q.industry || void 0,
      region: q.region || void 0,
      owner_id: ownerId || void 0,
      sort: q.sort || "-updated_at"
    };
    if (q.view === "pending") {
      const data = await api.customers({ ...baseParams, status: "active", follow_up_status: "pending", pending_follow_up: "true", page: 1, page_size: 100 });
      let items2 = listOf(data);
      const serverFlagged = items2.some((it) => it.follow_up_pending !== void 0 || it.next_follow_up_at !== void 0);
      const needsDetail = !serverFlagged && items2.length > 0;
      if (needsDetail) {
        const details = await mapLimit(items2, 6, (it) => api.customer(it.id));
        items2 = items2.map((it, i) => {
          const d = details[i];
          if (!d) return it;
          const pending = (d.follow_ups || []).filter((f) => f.status === "pending").sort((a, b) => String(a.next_action_at || "").localeCompare(String(b.next_action_at || "")));
          return { ...it, follow_up_pending: pending.length > 0, follow_ups: d.follow_ups || [], next_follow_up_at: pending[0] ? pending[0].next_action_at : null };
        });
      }
      const filtered = serverFlagged ? items2.filter((it) => it.follow_up_pending !== void 0 ? !!it.follow_up_pending : !!it.next_follow_up_at) : filterPending(items2);
      const pageSize = Number(q.page_size) || 20;
      const page = Math.max(1, Number(q.page) || 1);
      return { items: filtered.slice((page - 1) * pageSize, page * pageSize), total: filtered.length, page, page_size: pageSize };
    }
    return api.customers({
      ...baseParams,
      status: q.view === "archived" ? "archived" : void 0,
      page: q.page,
      page_size: q.page_size
    });
  }, [q.view, q.search, q.industry, q.region, q.owner, q.page, q.page_size, q.sort, meId]);
  const res = useResource(load, [q.view, q.search, q.industry, q.region, q.owner, q.page, q.page_size, q.sort, ctx.pageNonce]);
  const items = listOf(res.data);
  const total = totalOf(res.data, items);
  const loading = res.loading && !res.data;
  const optionsRes = useResource(() => api.customers({ page_size: 100, sort: "-updated_at" }), [ctx.pageNonce]);
  const options = (0, import_react6.useMemo)(() => {
    const arr = listOf(optionsRes.data);
    const inds = /* @__PURE__ */ new Set();
    const regs = /* @__PURE__ */ new Set();
    const owners = /* @__PURE__ */ new Map();
    arr.forEach((c) => {
      if (c.industry) inds.add(c.industry);
      if (c.region) regs.add(c.region);
      if (c.owner_id) owners.set(c.owner_id, c.owner_name || c.owner_id);
    });
    if (ctx.users && ctx.users.length) ctx.users.forEach((u) => owners.set(u.id, u.name));
    if (ctx.me) owners.set(ctx.me.id, ctx.me.name);
    return { industries: Array.from(inds), regions: Array.from(regs), owners: Array.from(owners.entries()).map(([id, name]) => ({ id, name })) };
  }, [optionsRes.data, ctx.users, ctx.me]);
  const applySearch = (e) => {
    if (e) e.preventDefault();
    setQuery({ search: searchInput.trim() });
  };
  const clearFilters = () => {
    setSearchInput("");
    setQuery({ view: "", search: "", industry: "", region: "", owner: "", page: 1 });
  };
  const viewPill = (view, label) => /* @__PURE__ */ h(Pill, { selected: (q.view || "") === view, onClick: () => setQuery({ view, page: 1 }) }, label);
  const onActionDone = (payload, type) => {
    setDlg(null);
    res.reload();
    optionsRes.reload();
    if (type === "merge" && payload && payload.id) {
      navigateTo(`/customers/${payload.id}`);
    }
  };
  return /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(
    PageHeader,
    {
      eyebrow: "客户管理",
      title: "客户",
      description: "维护客户档案、联系人与跟进记录；从录入助手生成草稿，核对后再创建。",
      actions: /* @__PURE__ */ h(Fragment, null, !wide ? /* @__PURE__ */ h(Button, { icon: "bot", onClick: () => setIntakeOpen(true) }, "录入助手") : null, canWrite ? /* @__PURE__ */ h("a", { className: "xs-btn xs-btn--primary", href: "#/customers/new" }, /* @__PURE__ */ h(Icon, { name: "plus", size: 16 }), /* @__PURE__ */ h("span", { className: "xs-btn__label" }, "新增客户")) : /* @__PURE__ */ h(Badge, { tone: "neutral", icon: "lock" }, "当前角色只读"))
    }
  ), /* @__PURE__ */ h("div", { className: cx("xs-split", wide ? "xs-split--with-aside" : "") }, /* @__PURE__ */ h("div", { className: "xs-stack" }, /* @__PURE__ */ h("div", { className: "xs-filter-pills", role: "group", "aria-label": "客户快捷筛选" }, viewPill("", "全部"), viewPill("mine", "我的"), viewPill("pending", "待跟进"), viewPill("archived", "已归档"), q.view === "pending" ? /* @__PURE__ */ h("span", { className: "xs-small xs-muted" }, /* @__PURE__ */ h(Icon, { name: "info", size: 12 }), " 展示存在“待跟进”跟进记录的客户") : null), /* @__PURE__ */ h("form", { className: "xs-filterbar", onSubmit: applySearch, role: "search", "aria-label": "筛选客户" }, /* @__PURE__ */ h("div", { className: "xs-filterbar__item xs-filterbar__item--grow" }, /* @__PURE__ */ h("label", { htmlFor: "xs-cust-search" }, "搜索客户"), /* @__PURE__ */ h(
    Input,
    {
      id: "xs-cust-search",
      type: "search",
      placeholder: "客户名称 / 联系人 / 电话 / 信用代码",
      value: searchInput,
      onChange: (e) => setSearchInput(e.target.value)
    }
  )), /* @__PURE__ */ h("div", { className: "xs-filterbar__item" }, /* @__PURE__ */ h("label", { htmlFor: "xs-cust-industry" }, "行业"), /* @__PURE__ */ h(Select, { id: "xs-cust-industry", value: q.industry || "", onChange: (e) => setQuery({ industry: e.target.value }) }, /* @__PURE__ */ h("option", { value: "" }, "全部行业"), options.industries.map((x) => /* @__PURE__ */ h("option", { key: x, value: x }, x)), q.industry && !options.industries.includes(q.industry) ? /* @__PURE__ */ h("option", { value: q.industry }, q.industry) : null)), /* @__PURE__ */ h("div", { className: "xs-filterbar__item" }, /* @__PURE__ */ h("label", { htmlFor: "xs-cust-region" }, "地区"), /* @__PURE__ */ h(Select, { id: "xs-cust-region", value: q.region || "", onChange: (e) => setQuery({ region: e.target.value }) }, /* @__PURE__ */ h("option", { value: "" }, "全部地区"), options.regions.map((x) => /* @__PURE__ */ h("option", { key: x, value: x }, x)), q.region && !options.regions.includes(q.region) ? /* @__PURE__ */ h("option", { value: q.region }, q.region) : null)), /* @__PURE__ */ h("div", { className: "xs-filterbar__item" }, /* @__PURE__ */ h("label", { htmlFor: "xs-cust-owner" }, "负责人"), /* @__PURE__ */ h(Select, { id: "xs-cust-owner", value: q.owner || "", onChange: (e) => setQuery({ owner: e.target.value }) }, /* @__PURE__ */ h("option", { value: "" }, "全部负责人"), options.owners.map((o) => /* @__PURE__ */ h("option", { key: o.id, value: o.id }, o.name)), q.owner && !options.owners.some((o) => o.id === q.owner) ? /* @__PURE__ */ h("option", { value: q.owner }, q.owner) : null)), /* @__PURE__ */ h("div", { className: "xs-filterbar__actions" }, /* @__PURE__ */ h(Button, { variant: "primary", type: "submit", icon: "search" }, "查询"), /* @__PURE__ */ h(Button, { icon: "refresh", onClick: clearFilters, disabled: !q.search && !q.industry && !q.region && !q.owner && !q.view && Number(q.page) <= 1 }, "清除筛选"))), res.error && !res.data ? /* @__PURE__ */ h(ErrorState, { error: res.error, title: "客户列表加载失败", onRetry: res.reload }) : loading ? /* @__PURE__ */ h(Card, null, /* @__PURE__ */ h(LoadingBlock, { label: "正在加载客户列表", rows: 5 })) : !items.length ? q.search || q.industry || q.region || q.owner || q.view ? /* @__PURE__ */ h(Card, null, /* @__PURE__ */ h(
    EmptyState2,
    {
      icon: "search",
      title: q.view === "archived" ? "没有已归档的客户" : q.view === "pending" ? "没有待跟进的客户" : "没有符合筛选条件的客户",
      description: "可调整关键词或筛选条件，或清除筛选查看全部客户。",
      action: /* @__PURE__ */ h(Button, { variant: "primary", icon: "refresh", onClick: clearFilters }, "清除筛选")
    }
  )) : /* @__PURE__ */ h(Card, null, /* @__PURE__ */ h(
    EmptyState2,
    {
      icon: "users",
      title: "还没有客户",
      description: "新增第一个客户后，即可记录联系人、跟进和需求。也可以先使用录入助手生成草稿。",
      action: canWrite ? /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h("a", { className: "xs-btn xs-btn--primary", href: "#/customers/new" }, /* @__PURE__ */ h(Icon, { name: "plus", size: 16 }), " 新增客户"), !wide ? /* @__PURE__ */ h(Button, { icon: "bot", onClick: () => setIntakeOpen(true) }, "录入助手") : null) : null
    }
  )) : /* @__PURE__ */ h("div", null, /* @__PURE__ */ h("div", { className: "xs-row xs-row--between", style: { marginBottom: 8 } }, /* @__PURE__ */ h("span", { className: "xs-filter-count" }, "共 ", total, " 个客户", q.page_size ? ` · 第 ${q.page} / ${Math.max(1, Math.ceil(total / Number(q.page_size || 20)))} 页` : ""), res.loading ? /* @__PURE__ */ h("span", { className: "xs-small xs-muted xs-row xs-row--tight", role: "status" }, /* @__PURE__ */ h(Skeleton, { width: 60, height: 10 }), " 更新中…") : null), /* @__PURE__ */ h(TableWrap, { label: "客户列表" }, /* @__PURE__ */ h("thead", null, /* @__PURE__ */ h("tr", null, /* @__PURE__ */ h(Th, null, "客户名称"), /* @__PURE__ */ h(Th, null, "地区 / 行业"), /* @__PURE__ */ h(Th, null, "负责人 / 来源"), /* @__PURE__ */ h(Th, null, "最近跟进"), /* @__PURE__ */ h(Th, null, "需求 / 联系人"), /* @__PURE__ */ h(Th, null, "状态"), /* @__PURE__ */ h(Th, null, "操作"))), /* @__PURE__ */ h("tbody", null, items.map((c) => {
    const readOnly = c.status === "archived" || c.status === "merged" || c.read_only;
    const pendingFups = (c.follow_ups || []).filter((f) => f.status === "pending");
    return /* @__PURE__ */ h("tr", { key: c.id }, /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("div", { className: "xs-table__cell--strong" }, /* @__PURE__ */ h("a", { href: `#/customers/${c.id}` }, c.name)), /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, c.primary_contact_name || c.primary_contact && c.primary_contact.name || "暂无联系人", c.phone ? ` · ${c.phone}` : "")), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("div", null, c.region || "—"), /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, c.industry || "—")), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("div", null, c.owner_name || "未分配"), /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, c.source || "—")), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("div", null, c.last_follow_up_at ? fmtDate(c.last_follow_up_at) : "暂无跟进"), c.follow_up_pending || pendingFups.length ? /* @__PURE__ */ h("div", { className: "xs-small" }, /* @__PURE__ */ h(Badge, { tone: "warning" }, "待跟进"), c.next_follow_up_at ? /* @__PURE__ */ h("span", { className: "xs-muted" }, " ", fmtDate(c.next_follow_up_at)) : null) : null), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("div", null, /* @__PURE__ */ h("span", { className: "xs-mono" }, c.requirement_count ?? 0), " 个需求"), /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, c.contact_count ?? (c.contacts || []).length, " 位联系人")), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h(StatusBadge, { map: CUSTOMER_STATUS, status: c.status, fallback: c.status_label }), c.merged_into && c.merged_into.id ? /* @__PURE__ */ h("div", { className: "xs-small", style: { marginTop: 4 } }, /* @__PURE__ */ h("a", { href: `#/customers/${c.merged_into.id}` }, "已并入 ", c.merged_into.name)) : null), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("div", { className: "xs-inline-actions" }, /* @__PURE__ */ h("a", { className: "xs-btn xs-btn--secondary xs-btn--compact", href: `#/customers/${c.id}` }, "查看详情"), canReq && !readOnly ? /* @__PURE__ */ h("a", { className: "xs-btn xs-btn--ghost xs-btn--compact", href: `#/requirements?customer=${encodeURIComponent(c.id)}&new=1` }, "新增需求") : null, /* @__PURE__ */ h(
      ActionsMenu,
      {
        label: `${c.name} 更多操作`,
        items: [
          { label: "查看详情", icon: "eye", onClick: () => navigateTo(`/customers/${c.id}`) },
          canReq && !readOnly ? { label: "新增需求", icon: "plus", onClick: () => navigateTo(`/requirements?customer=${encodeURIComponent(c.id)}&new=1`) } : null,
          { divider: true },
          canArchive && !readOnly ? { label: "归档客户", icon: "archive", danger: true, onClick: () => setDlg({ type: "archive", customer: c }) } : { label: "归档客户", icon: "archive", disabled: true, hint: readOnly ? "已归档/已合并客户只读" : "需要客户归档权限" },
          canTransfer && !readOnly ? { label: "转移归属", icon: "transfer", onClick: () => setDlg({ type: "transfer", customer: c }) } : { label: "转移归属", icon: "transfer", disabled: true, hint: readOnly ? "已归档/已合并客户只读" : "需要客户转移权限" },
          isAdmin && !readOnly ? { label: "合并客户", icon: "merge", danger: true, onClick: () => setDlg({ type: "merge", customer: c }) } : { label: "合并客户", icon: "merge", disabled: true, hint: readOnly ? "已归档/已合并客户只读" : "仅管理员可合并" }
        ]
      }
    ))));
  }))), /* @__PURE__ */ h(
    Pagination,
    {
      page: Number(q.page) || 1,
      pageSize: Number(q.page_size) || 20,
      total,
      onChange: (p) => setQuery({ page: p }, { resetPage: false }),
      onPageSize: (s) => setQuery({ page_size: s, page: 1 }),
      label: "客户列表分页"
    }
  ))), wide ? /* @__PURE__ */ h("aside", { className: "xs-aside", "aria-label": "客户录入助手" }, /* @__PURE__ */ h("div", { className: "xs-aside__head" }, /* @__PURE__ */ h("div", null, /* @__PURE__ */ h("div", { className: "xs-aside__title" }, /* @__PURE__ */ h(Icon, { name: "bot", size: 16 }), " 客户录入助手"), /* @__PURE__ */ h("div", { className: "xs-aside__desc" }, "先预览、后确认：助手不直接创建客户。"))), /* @__PURE__ */ h(IntakeAssistant, { ctx })) : null), !wide ? /* @__PURE__ */ h(Drawer, { open: intakeOpen, title: "客户录入助手", subtitle: "先预览、后确认：助手不直接创建客户", size: "md", icon: "bot", onClose: () => setIntakeOpen(false) }, /* @__PURE__ */ h(IntakeAssistant, { ctx, onClose: () => setIntakeOpen(false) })) : null, /* @__PURE__ */ h(
    CustomerActionDialogs,
    {
      ctx,
      action: dlg,
      onClose: () => setDlg(null),
      onDone: onActionDone
    }
  ));
}
function validateContact(c, idx) {
  const errors = {};
  if (!c.name || !c.name.trim()) errors.name = "联系人姓名必填";
  else if (c.name.trim().length > 120) errors.name = "姓名过长（最多 120 字）";
  const phone = (c.phone || "").trim();
  const email = (c.email || "").trim();
  if (!phone && !email) {
    errors.contact = "至少填写电话或邮箱之一";
  } else {
    if (phone && !/^[0-9+\-\s()]{6,24}$/.test(phone)) errors.phone = "电话格式不正确（6–24 位数字/常见分隔符）";
    if (email && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) errors.email = "邮箱格式不正确";
  }
  if (c.email && c.email.length > 200) errors.email = "邮箱过长";
  return errors;
}
function validateCustomerForm(form) {
  const errors = {};
  if (!form.name || !form.name.trim()) errors.name = "客户名称必填";
  else if (form.name.trim().length > 200) errors.name = "客户名称过长（最多 200 字）";
  const uscc = (form.uscc || "").trim().toUpperCase();
  if (!uscc) errors.uscc = "统一社会信用代码必填";
  else if (!/^[0-9A-HJ-NPQRTUWXY]{18}$/.test(uscc)) errors.uscc = "信用代码需为 18 位数字/大写字母（不含 I、O、S、V、Z）";
  const contacts = form.contacts || [];
  if (!contacts.length) {
    errors.contacts = "至少需要一位联系人";
  } else {
    const active = contacts.filter((c) => c && (c.name || c.phone || c.email));
    if (!active.length) errors.contacts = "至少填写一位联系人的姓名与联系方式";
    contacts.forEach((c, i) => {
      const ce = validateContact(c, i);
      Object.keys(ce).forEach((k) => {
        errors[`contacts[${i}].${k}`] = ce[k];
      });
    });
    const primaries = contacts.filter((c) => c.is_primary);
    if (primaries.length !== 1) errors.contacts = "有且仅能有一位主联系人";
  }
  return errors;
}
function emptyContact(primary) {
  return { name: "", role: "", phone: "", email: "", is_primary: !!primary };
}
function CustomerNewPage({ ctx }) {
  const [form, setForm] = (0, import_react6.useState)({ name: "", uscc: "", industry: "", region: "", owner_id: ctx.me ? ctx.me.id : "", source: "", notes: "", contacts: [emptyContact(true)], draft_id: "" });
  const [errors, setErrors] = (0, import_react6.useState)({});
  const [serverError, setServerError] = (0, import_react6.useState)(null);
  const [dup, setDup] = (0, import_react6.useState)(null);
  const [busy, setBusy] = (0, import_react6.useState)(false);
  const [prefilled, setPrefilled] = (0, import_react6.useState)(false);
  const [restored, setRestored] = (0, import_react6.useState)(false);
  const [ownerUsers, setOwnerUsers] = (0, import_react6.useState)(ctx.users || []);
  const idemRef = (0, import_react6.useRef)(null);
  const dirtyRef = (0, import_react6.useRef)(false);
  const [usersNote, setUsersNote] = (0, import_react6.useState)("");
  const [exiting, setExiting] = (0, import_react6.useState)(false);
  (0, import_react6.useEffect)(() => {
    let usedIntent = false;
    const intent = readLS(PENDING_INTENT_KEY, null);
    const saved = readLS(FORM_DRAFT_KEY, null);
    if (intent && intent.prefill) {
      const p = intent.prefill || {};
      const contacts = Array.isArray(p.contacts) && p.contacts.length ? p.contacts.map((c, i) => ({ name: c.name || "", role: c.role || "", phone: c.phone || "", email: c.email || "", is_primary: i === 0 || !!c.is_primary })) : [emptyContact(true)];
      const primIdx = Math.max(0, contacts.findIndex((c) => c.is_primary));
      contacts.forEach((c, i) => {
        c.is_primary = i === primIdx;
      });
      setForm({
        name: p.name || "",
        uscc: (p.uscc || "").toUpperCase(),
        industry: p.industry || "",
        region: p.region || "",
        owner_id: p.owner_id || (ctx.me ? ctx.me.id : ""),
        source: p.source || "录入助手",
        notes: p.notes || "",
        contacts,
        draft_id: intent.draft_id || ""
      });
      setPrefilled(true);
      usedIntent = true;
      writeLS(PENDING_INTENT_KEY, null);
    } else if (saved && saved.form) {
      setForm({ ...saved.form, contacts: saved.form.contacts && saved.form.contacts.length ? saved.form.contacts : [emptyContact(true)] });
      setRestored(true);
    }
    try {
      if (usedIntent) window.localStorage.removeItem(PENDING_INTENT_KEY);
    } catch (e) {
    }
  }, []);
  (0, import_react6.useEffect)(() => {
    if (ctx.users && ctx.users.length) {
      setOwnerUsers(ctx.users);
    } else if (ctx.isAdmin) {
      api.users({ page_size: 100 }).then((d) => {
        const arr = listOf(d).filter((u) => u.active !== false);
        setOwnerUsers(arr);
      }).catch(() => setUsersNote("无法加载用户列表，仅可选择本人"));
    } else {
      setUsersNote("非管理员仅可选择本人；如需转交请联系管理员");
    }
  }, [ctx.users, ctx.isAdmin]);
  (0, import_react6.useEffect)(() => {
    const t = window.setTimeout(() => {
      if (dirtyRef.current) writeLS(FORM_DRAFT_KEY, { form, savedAt: (/* @__PURE__ */ new Date()).toISOString() });
    }, 350);
    return () => window.clearTimeout(t);
  }, [form]);
  const update = (patch2) => {
    dirtyRef.current = true;
    idemRef.current = null;
    setDup(null);
    setForm((f) => ({ ...f, ...patch2 }));
  };
  const clearError = (key) => {
    setErrors((e) => {
      if (!e[key]) return e;
      const next = { ...e };
      delete next[key];
      return next;
    });
  };
  const updateContactField = (idx, key, value) => {
    dirtyRef.current = true;
    idemRef.current = null;
    setForm((f) => {
      const contacts = f.contacts.map((c, i) => i === idx ? { ...c, [key]: value } : c);
      return { ...f, contacts };
    });
    clearError(`contacts[${idx}].${key}`);
    clearError("contacts");
  };
  const setPrimary = (idx) => {
    dirtyRef.current = true;
    idemRef.current = null;
    setForm((f) => ({ ...f, contacts: f.contacts.map((c, i) => ({ ...c, is_primary: i === idx })) }));
    clearError("contacts");
  };
  const addContact = () => {
    dirtyRef.current = true;
    idemRef.current = null;
    setForm((f) => ({ ...f, contacts: [...f.contacts, emptyContact(f.contacts.length === 0)] }));
  };
  const removeContact = (idx) => {
    dirtyRef.current = true;
    idemRef.current = null;
    setForm((f) => {
      let contacts = f.contacts.filter((_, i) => i !== idx);
      if (!contacts.length) contacts = [emptyContact(true)];
      if (!contacts.some((c) => c.is_primary)) contacts = contacts.map((c, i) => ({ ...c, is_primary: i === 0 }));
      return { ...f, contacts };
    });
  };
  const saveDraft = (showToast = true) => {
    writeLS(FORM_DRAFT_KEY, { form, savedAt: (/* @__PURE__ */ new Date()).toISOString() });
    dirtyRef.current = false;
    if (showToast) ctx.toast("success", "客户表单草稿已保存到本机（未提交，不会进入业务选择）");
  };
  const clearDraft = () => {
    writeLS(FORM_DRAFT_KEY, null);
    writeLS(PENDING_INTENT_KEY, null);
  };
  const submit = async (e) => {
    if (e) e.preventDefault();
    if (busy) return;
    const errs = validateCustomerForm(form);
    setErrors(errs);
    setDup(null);
    setServerError(null);
    if (Object.keys(errs).length) {
      ctx.toast("warning", "请先修正标出的字段再提交");
      const first = document.querySelector(".xs-field--error input, .xs-field--error textarea, .xs-field--error select");
      if (first && first.focus) first.focus();
      return;
    }
    setBusy(true);
    if (!idemRef.current) idemRef.current = genKey("customer");
    const payload = {
      name: form.name.trim(),
      uscc: form.uscc.trim().toUpperCase(),
      industry: form.industry.trim() || null,
      region: form.region.trim() || null,
      owner_id: form.owner_id || null,
      source: form.source.trim() || null,
      notes: form.notes.trim() || null,
      contacts: form.contacts.map((c, i) => ({ name: (c.name || "").trim(), role: (c.role || "").trim() || null, phone: (c.phone || "").trim() || null, email: (c.email || "").trim() || null, is_primary: i === (form.contacts.findIndex((x) => x.is_primary) >= 0 ? form.contacts.findIndex((x) => x.is_primary) : 0) })),
      draft_id: form.draft_id || null
    };
    try {
      const res = await api.createCustomer(payload, idemRef.current);
      dirtyRef.current = false;
      clearDraft();
      ctx.toast("success", `客户「${res.name || payload.name}」已创建`);
      setBusy(false);
      if (res && res.id) navigateTo(`/customers/${res.id}`);
      else navigateTo("/customers");
    } catch (err) {
      setBusy(false);
      if (err && err.status === 409 && (err.code === "DUPLICATE_USCC" || /信用代码/.test(err.message || ""))) {
        const e0 = (err.errors || []).find((x) => x.existing_customer_id || x.field === "uscc") || {};
        const existing = { id: e0.existing_customer_id || err.problem && err.problem.existing_customer_id || "", name: e0.existing_customer_name || err.problem && err.problem.existing_customer_name || "" };
        setDup(existing);
        setErrors((x) => ({ ...x, uscc: "该统一社会信用代码已存在，不能重复创建" }));
        ctx.toast("warning", "统一社会信用代码已存在，请查看下方已有客户");
      } else if (err && err.status === 422 && Array.isArray(err.errors) && err.errors.length) {
        const fieldErrs = {};
        err.errors.forEach((f) => {
          if (!f || !f.field) return;
          const key = f.field;
          if (!fieldErrs[key]) fieldErrs[key] = f.message || f.reason || "校验失败";
        });
        setErrors((x) => ({ ...x, ...fieldErrs }));
        setServerError(err);
        ctx.toast("error", `提交失败：${errorText(err)}`, { error: err });
      } else {
        setServerError(err);
        ctx.toast("error", `创建客户失败：${errorText(err)}`, { error: err });
      }
    }
  };
  const ownerOptions = (0, import_react6.useMemo)(() => {
    const map = /* @__PURE__ */ new Map();
    (ownerUsers || []).forEach((u) => map.set(u.id, `${u.name}${u.role_label || u.role ? `（${u.role_label || ROLE_LABELS[u.role] || u.role}）` : ""}`));
    if (ctx.me) map.set(ctx.me.id, `${ctx.me.name}（本人）`);
    return Array.from(map.entries()).map(([id, label]) => ({ id, label }));
  }, [ownerUsers, ctx.me]);
  const goBack = () => {
    if (dirtyRef.current) {
      setExiting(true);
    } else {
      navigateTo("/customers");
    }
  };
  return /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(
    PageHeader,
    {
      eyebrow: "客户管理 / 新增客户",
      title: "新增客户",
      description: "填写客户基本信息与至少一位联系人。带 * 为必填；草稿仅保存在本机，提交后才会写入客户档案。",
      back: { label: "返回客户列表", onClick: goBack },
      actions: /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(Button, { icon: "archive", onClick: () => saveDraft(), disabled: busy }, "保存草稿"), /* @__PURE__ */ h(Button, { icon: "trash", variant: "ghost", onClick: () => {
        clearDraft();
        setForm({ name: "", uscc: "", industry: "", region: "", owner_id: ctx.me ? ctx.me.id : "", source: "", notes: "", contacts: [emptyContact(true)], draft_id: "" });
        setErrors({});
        setServerError(null);
        setDup(null);
        dirtyRef.current = false;
        idemRef.current = null;
        ctx.toast("info", "已清空本地草稿与表单");
      }, disabled: busy }, "清除草稿"))
    }
  ), prefilled ? /* @__PURE__ */ h("div", { style: { marginBottom: 16 } }, /* @__PURE__ */ h(Notice, { tone: "info", title: "已从录入助手预填" }, "以下字段来自录入助手草稿，尚未写入客户档案。请逐项核对（特别是名称、信用代码与联系方式），补齐后点击“创建客户”。")) : null, restored ? /* @__PURE__ */ h("div", { style: { marginBottom: 16 } }, /* @__PURE__ */ h(Notice, { tone: "info", title: "已恢复本机草稿" }, "已恢复上次未提交的表单内容（仅保存在当前浏览器）。")) : null, /* @__PURE__ */ h("form", { onSubmit: submit, noValidate: true }, /* @__PURE__ */ h("div", { className: "xs-stack" }, /* @__PURE__ */ h(Card, { title: "基本信息", subtitle: "信用代码需为 18 位且校验位正确；同租户内不可重复。" }, /* @__PURE__ */ h("div", { className: "xs-form-grid" }, /* @__PURE__ */ h(Field, { label: "客户名称", htmlFor: "xs-c-name", required: true, error: errors.name, className: "xs-field--full" }, /* @__PURE__ */ h(Input, { id: "xs-c-name", value: form.name, invalid: !!errors.name, onChange: (e) => {
    update({ name: e.target.value });
    clearError("name");
  }, placeholder: "请填写营业执照上的客户全称", autoFocus: true })), /* @__PURE__ */ h(Field, { label: "统一社会信用代码（USCC）", htmlFor: "xs-c-uscc", required: true, error: errors.uscc, hint: "18 位数字/大写字母；提交时由服务端校验校验位与租户内唯一性" }, /* @__PURE__ */ h(
    Input,
    {
      id: "xs-c-uscc",
      value: form.uscc,
      invalid: !!errors.uscc,
      maxLength: 18,
      autoComplete: "off",
      onChange: (e) => {
        update({ uscc: e.target.value.toUpperCase() });
        clearError("uscc");
      },
      placeholder: "例如 91330200XXXXXXXXXX"
    }
  )), /* @__PURE__ */ h(Field, { label: "行业", htmlFor: "xs-c-industry" }, /* @__PURE__ */ h(Input, { id: "xs-c-industry", value: form.industry, onChange: (e) => update({ industry: e.target.value }), placeholder: "例如：汽车零部件 / 家电" })), /* @__PURE__ */ h(Field, { label: "地区", htmlFor: "xs-c-region" }, /* @__PURE__ */ h(Input, { id: "xs-c-region", value: form.region, onChange: (e) => update({ region: e.target.value }), placeholder: "例如：华东 / 浙江宁波" })), /* @__PURE__ */ h(Field, { label: "负责人", htmlFor: "xs-c-owner", hint: usersNote || "默认归属本人；管理员可指定其他有效用户" }, /* @__PURE__ */ h(Select, { id: "xs-c-owner", value: form.owner_id || "", onChange: (e) => update({ owner_id: e.target.value }) }, /* @__PURE__ */ h("option", { value: "" }, "默认归属本人"), ownerOptions.map((o) => /* @__PURE__ */ h("option", { key: o.id, value: o.id }, o.label)))), /* @__PURE__ */ h(Field, { label: "来源", htmlFor: "xs-c-source" }, /* @__PURE__ */ h(Input, { id: "xs-c-source", value: form.source, onChange: (e) => update({ source: e.target.value }), placeholder: "例如：展会 / 转介绍 / 录入助手" })), /* @__PURE__ */ h(Field, { label: "备注", htmlFor: "xs-c-notes", className: "xs-field--full" }, /* @__PURE__ */ h(Textarea, { id: "xs-c-notes", rows: 3, value: form.notes, onChange: (e) => update({ notes: e.target.value }), placeholder: "补充地址、合作背景、特别约定等" }))), dup ? /* @__PURE__ */ h(
    Notice,
    {
      tone: "warning",
      title: "统一社会信用代码已存在",
      action: dup.id ? /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h("a", { className: "xs-btn xs-btn--secondary xs-btn--compact", href: `#/customers/${dup.id}` }, "查看已有客户", dup.name ? `：${dup.name}` : ""), /* @__PURE__ */ h("a", { className: "xs-btn xs-btn--ghost xs-btn--compact", href: `#/customers/${dup.id}` }, "建议：在已有客户中补充联系人/跟进")) : null
    },
    "该信用代码已对应一个现有客户，未创建重复档案。请打开已有客户补充信息；如确认是同一集团的不同主体，请核对信用代码后再试。"
  ) : null), /* @__PURE__ */ h(
    Card,
    {
      title: "联系人",
      subtitle: "至少一位；需填写姓名与电话/邮箱之一。有且仅有一位主联系人。",
      actions: /* @__PURE__ */ h(Button, { icon: "plus", size: "sm", onClick: addContact }, "添加联系人")
    },
    errors.contacts ? /* @__PURE__ */ h("div", { style: { marginBottom: 12 } }, /* @__PURE__ */ h(Notice, { tone: "danger" }, errors.contacts)) : null,
    /* @__PURE__ */ h("div", { className: "xs-col xs-col--loose" }, form.contacts.map((c, idx) => {
      const eName = errors[`contacts[${idx}].name`];
      const ePhone = errors[`contacts[${idx}].phone`];
      const eEmail = errors[`contacts[${idx}].email`];
      const eContact = errors[`contacts[${idx}].contact`];
      return /* @__PURE__ */ h("div", { key: idx, className: "xs-settings-card" }, /* @__PURE__ */ h("div", { className: "xs-row xs-row--between", style: { marginBottom: 8 } }, /* @__PURE__ */ h("label", { className: "xs-check" }, /* @__PURE__ */ h("input", { type: "radio", name: "xs-primary-contact", checked: !!c.is_primary, onChange: () => setPrimary(idx) }), /* @__PURE__ */ h("span", { className: "xs-check__label" }, /* @__PURE__ */ h("span", { className: "xs-strong" }, "联系人 ", idx + 1, c.is_primary ? " · 主联系人" : ""), /* @__PURE__ */ h("span", { className: "xs-check__hint" }, "选择为主联系人"))), /* @__PURE__ */ h(Button, { size: "sm", variant: "ghost", icon: "trash", onClick: () => removeContact(idx), disabled: form.contacts.length <= 1, title: form.contacts.length <= 1 ? "至少保留一位联系人" : "移除该联系人" }, "移除")), /* @__PURE__ */ h("div", { className: "xs-form-grid" }, /* @__PURE__ */ h(Field, { label: "姓名", htmlFor: `xs-ct-name-${idx}`, required: true, error: eName }, /* @__PURE__ */ h(Input, { id: `xs-ct-name-${idx}`, value: c.name, invalid: !!eName, onChange: (e) => updateContactField(idx, "name", e.target.value), placeholder: "联系人姓名" })), /* @__PURE__ */ h(Field, { label: "职位/角色", htmlFor: `xs-ct-role-${idx}` }, /* @__PURE__ */ h(Input, { id: `xs-ct-role-${idx}`, value: c.role, onChange: (e) => updateContactField(idx, "role", e.target.value), placeholder: "例如：采购经理 / 研发工程师" })), /* @__PURE__ */ h(Field, { label: "电话", htmlFor: `xs-ct-phone-${idx}`, error: ePhone || (eContact && !c.phone && !c.email ? "请填写电话或邮箱" : ""), required: !c.email }, /* @__PURE__ */ h(Input, { id: `xs-ct-phone-${idx}`, value: c.phone, invalid: !!ePhone, onChange: (e) => updateContactField(idx, "phone", e.target.value), placeholder: "手机或座机", inputMode: "tel" })), /* @__PURE__ */ h(Field, { label: "邮箱", htmlFor: `xs-ct-email-${idx}`, error: eEmail, required: !c.phone }, /* @__PURE__ */ h(Input, { id: `xs-ct-email-${idx}`, value: c.email, invalid: !!eEmail, onChange: (e) => updateContactField(idx, "email", e.target.value), placeholder: "name@company.com", inputMode: "email" }))));
    }))
  ), serverError ? /* @__PURE__ */ h(Notice, { tone: "danger", title: "提交失败，已保留您填写的内容" }, errorText(serverError), errorMeta(serverError) ? /* @__PURE__ */ h("div", { className: "xs-small xs-mono", style: { marginTop: 4 } }, errorMeta(serverError)) : null, serverError.errors && serverError.errors.length ? /* @__PURE__ */ h("ul", { className: "xs-small", style: { marginTop: 6 } }, serverError.errors.slice(0, 8).map((f, i) => /* @__PURE__ */ h("li", { key: i }, "· ", f.field || "字段", "：", f.message || f.reason || "校验失败"))) : null) : null), /* @__PURE__ */ h("div", { className: "xs-row xs-row--between", style: { marginTop: 20 } }, /* @__PURE__ */ h("span", { className: "xs-small xs-muted" }, "提交后创建客户与联系人并进入详情；未提交内容不会进入业务选择。"), /* @__PURE__ */ h("div", { className: "xs-row" }, /* @__PURE__ */ h(Button, { onClick: goBack, disabled: busy }, "取消"), /* @__PURE__ */ h(Button, { icon: "archive", onClick: () => saveDraft(), disabled: busy }, "保存草稿"), /* @__PURE__ */ h(Button, { type: "submit", variant: "primary", icon: "check", loading: busy, disabled: busy }, "创建客户")))), /* @__PURE__ */ h(
    ConfirmDialog,
    {
      open: exiting,
      title: "放弃未保存的客户信息？",
      message: "当前表单有未提交的内容。返回客户列表后，未保存的修改会丢失（已保存的本地草稿仍可恢复）。",
      confirmLabel: "放弃并返回列表",
      tone: "danger",
      onConfirm: () => {
        setExiting(false);
        navigateTo("/customers");
      },
      onClose: () => setExiting(false),
      icon: "alert"
    },
    /* @__PURE__ */ h("div", { className: "xs-row", style: { marginTop: 8 } }, /* @__PURE__ */ h(
      Button,
      {
        onClick: () => {
          setExiting(false);
          saveDraft();
        }
      },
      "保存草稿后返回"
    ))
  ));
}
function ContactDrawer({ open, ctx, customerId, contact, onClose, onDone }) {
  const editing = !!contact;
  const [form, setForm] = (0, import_react6.useState)({ name: "", role: "", phone: "", email: "", is_primary: false, active: true });
  const [errors, setErrors] = (0, import_react6.useState)({});
  const [serverError, setServerError] = (0, import_react6.useState)(null);
  const [busy, setBusy] = (0, import_react6.useState)(false);
  (0, import_react6.useEffect)(() => {
    if (!open) return;
    setErrors({});
    setServerError(null);
    if (contact) {
      setForm({ name: contact.name || "", role: contact.role || "", phone: contact.phone || "", email: contact.email || "", is_primary: !!contact.is_primary, active: contact.active !== false });
    } else {
      setForm({ name: "", role: "", phone: "", email: "", is_primary: false, active: true });
    }
  }, [open, contact]);
  const submit = async () => {
    const errs = validateContact(form);
    setErrors(errs);
    if (Object.keys(errs).length) return;
    setBusy(true);
    setServerError(null);
    try {
      const payload = { name: form.name.trim(), role: form.role.trim() || null, phone: form.phone.trim() || null, email: form.email.trim() || null, is_primary: !!form.is_primary, active: !!form.active };
      let res;
      if (editing) {
        res = await api.updateContact(contact.id, payload);
      } else {
        res = await api.addContact(customerId, payload);
      }
      ctx.toast("success", editing ? "联系人已更新" : "联系人已添加");
      if (onDone) onDone(res || {});
    } catch (e) {
      if (e && e.status === 422 && Array.isArray(e.errors)) {
        const fe = {};
        e.errors.forEach((f) => {
          if (f && f.field) fe[f.field === "contact" ? "contact" : f.field] = f.message || f.reason || "校验失败";
        });
        setErrors(fe);
      }
      setServerError(e);
    } finally {
      setBusy(false);
    }
  };
  return /* @__PURE__ */ h(
    Drawer,
    {
      open,
      title: editing ? "编辑联系人" : "添加联系人",
      subtitle: "同一客户仅允许一位主联系人；至少保留一位有效联系人。",
      icon: "user",
      size: "md",
      onClose,
      footer: /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(Button, { onClick: onClose, disabled: busy }, "取消"), /* @__PURE__ */ h(Button, { variant: "primary", icon: "check", loading: busy, onClick: submit }, "保存联系人"))
    },
    /* @__PURE__ */ h(Field, { label: "姓名", htmlFor: "xs-ct-d-name", required: true, error: errors.name }, /* @__PURE__ */ h(Input, { id: "xs-ct-d-name", value: form.name, invalid: !!errors.name, onChange: (e) => setForm((f) => ({ ...f, name: e.target.value })), placeholder: "联系人姓名", autoFocus: true })),
    /* @__PURE__ */ h(Field, { label: "职位/角色", htmlFor: "xs-ct-d-role" }, /* @__PURE__ */ h(Input, { id: "xs-ct-d-role", value: form.role, onChange: (e) => setForm((f) => ({ ...f, role: e.target.value })), placeholder: "例如：采购经理" })),
    /* @__PURE__ */ h(Field, { label: "电话", htmlFor: "xs-ct-d-phone", error: errors.phone || (errors.contact && !form.phone && !form.email ? "请填写电话或邮箱" : "") }, /* @__PURE__ */ h(Input, { id: "xs-ct-d-phone", value: form.phone, invalid: !!errors.phone, onChange: (e) => setForm((f) => ({ ...f, phone: e.target.value })), placeholder: "手机或座机", inputMode: "tel" })),
    /* @__PURE__ */ h(Field, { label: "邮箱", htmlFor: "xs-ct-d-email", error: errors.email }, /* @__PURE__ */ h(Input, { id: "xs-ct-d-email", value: form.email, invalid: !!errors.email, onChange: (e) => setForm((f) => ({ ...f, email: e.target.value })), placeholder: "name@company.com", inputMode: "email" })),
    /* @__PURE__ */ h(
      Checkbox2,
      {
        id: "xs-ct-d-primary",
        checked: !!form.is_primary,
        onChange: (v) => setForm((f) => ({ ...f, is_primary: v })),
        label: "设为主联系人",
        hint: "保存后其他联系人会自动取消主联系人标记（若停用当前主联系人，请先指定新的主联系人）。"
      }
    ),
    editing ? /* @__PURE__ */ h(
      Checkbox2,
      {
        id: "xs-ct-d-active",
        checked: !!form.active,
        onChange: (v) => setForm((f) => ({ ...f, active: v })),
        label: "有效联系人",
        hint: "停用后不计入有效联系人；不能停用最后一位有效联系人。"
      }
    ) : null,
    serverError ? /* @__PURE__ */ h(Notice, { tone: "danger", title: "保存失败" }, errorText(serverError), errorMeta(serverError) ? /* @__PURE__ */ h("div", { className: "xs-small xs-mono" }, errorMeta(serverError)) : null) : null
  );
}
function FollowupDrawer({ open, ctx, customerId, contacts, followup, onClose, onDone }) {
  const editing = !!followup;
  const [form, setForm] = (0, import_react6.useState)({ channel: "phone", summary: "", next_action: "", next_action_at: "", status: "recorded", contact_id: "", occurred_at: "" });
  const [errors, setErrors] = (0, import_react6.useState)({});
  const [serverError, setServerError] = (0, import_react6.useState)(null);
  const [busy, setBusy] = (0, import_react6.useState)(false);
  (0, import_react6.useEffect)(() => {
    if (!open) return;
    setErrors({});
    setServerError(null);
    if (followup) {
      setForm({
        channel: followup.channel || "phone",
        summary: followup.summary || "",
        next_action: followup.next_action || "",
        next_action_at: toLocalInput(followup.next_action_at),
        status: followup.status || "recorded",
        contact_id: followup.contact_id || "",
        occurred_at: toLocalInput(followup.occurred_at)
      });
    } else {
      setForm({ channel: "phone", summary: "", next_action: "", next_action_at: "", status: "recorded", contact_id: "", occurred_at: toLocalInput((/* @__PURE__ */ new Date()).toISOString()) });
    }
  }, [open, followup]);
  const submit = async () => {
    const errs = {};
    if (!form.summary.trim()) errs.summary = "跟进摘要必填";
    if (form.status === "pending" && !form.next_action_at) errs.next_action_at = "待跟进状态需要填写下次跟进时间";
    if (Object.keys(errs).length) {
      setErrors(errs);
      return;
    }
    setBusy(true);
    setServerError(null);
    try {
      let res;
      if (editing) {
        res = await api.updateFollowup(followup.id, {
          summary: form.summary.trim(),
          next_action: form.next_action.trim() || null,
          next_action_at: fromLocalInput(form.next_action_at),
          status: form.status
        });
      } else {
        res = await api.addFollowup(customerId, {
          channel: form.channel || null,
          summary: form.summary.trim(),
          next_action: form.next_action.trim() || null,
          next_action_at: fromLocalInput(form.next_action_at),
          occurred_at: fromLocalInput(form.occurred_at) || null,
          contact_id: form.contact_id || null,
          status: form.status
        });
      }
      ctx.toast("success", editing ? "跟进记录已更新" : "跟进记录已保存");
      if (onDone) onDone(res || {});
    } catch (e) {
      if (e && e.status === 422 && Array.isArray(e.errors)) {
        const fe = {};
        e.errors.forEach((f) => {
          if (f && f.field) fe[f.field] = f.message || f.reason || "校验失败";
        });
        setErrors(fe);
      }
      setServerError(e);
    } finally {
      setBusy(false);
    }
  };
  return /* @__PURE__ */ h(
    Drawer,
    {
      open,
      title: editing ? "编辑跟进记录" : "记录跟进",
      subtitle: "渠道、摘要与下次跟进安排；待跟进且超过计划时间会标记为逾期。",
      icon: "message",
      size: "md",
      onClose,
      footer: /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(Button, { onClick: onClose, disabled: busy }, "取消"), /* @__PURE__ */ h(Button, { variant: "primary", icon: "check", loading: busy, onClick: submit }, "保存跟进"))
    },
    !editing ? /* @__PURE__ */ h(Field, { label: "渠道", htmlFor: "xs-fu-channel" }, /* @__PURE__ */ h(Select, { id: "xs-fu-channel", value: form.channel, onChange: (e) => setForm((f) => ({ ...f, channel: e.target.value })) }, CHANNELS.map(([v, l]) => /* @__PURE__ */ h("option", { key: v, value: v }, l)))) : null,
    /* @__PURE__ */ h(Field, { label: "跟进摘要", htmlFor: "xs-fu-summary", required: true, error: errors.summary }, /* @__PURE__ */ h(Textarea, { id: "xs-fu-summary", rows: 4, value: form.summary, invalid: !!errors.summary, onChange: (e) => {
      setForm((f) => ({ ...f, summary: e.target.value }));
      setErrors((x) => ({ ...x, summary: "" }));
    }, placeholder: "沟通内容、客户反馈、关键约束与待办…", autoFocus: true })),
    /* @__PURE__ */ h(Field, { label: "下一步行动", htmlFor: "xs-fu-next" }, /* @__PURE__ */ h(Input, { id: "xs-fu-next", value: form.next_action, onChange: (e) => setForm((f) => ({ ...f, next_action: e.target.value })), placeholder: "例如：寄样 / 安排试模 / 补充阻燃测试报告" })),
    /* @__PURE__ */ h("div", { className: "xs-form-grid" }, /* @__PURE__ */ h(Field, { label: "下次跟进时间", htmlFor: "xs-fu-nextat", error: errors.next_action_at, hint: "填写后可按“待跟进”跟踪，到期未完成会标记逾期" }, /* @__PURE__ */ h(Input, { id: "xs-fu-nextat", type: "datetime-local", value: form.next_action_at, invalid: !!errors.next_action_at, onChange: (e) => {
      setForm((f) => ({ ...f, next_action_at: e.target.value }));
      setErrors((x) => ({ ...x, next_action_at: "" }));
    } })), /* @__PURE__ */ h(Field, { label: "跟进状态", htmlFor: "xs-fu-status" }, /* @__PURE__ */ h(Select, { id: "xs-fu-status", value: form.status, onChange: (e) => setForm((f) => ({ ...f, status: e.target.value })) }, /* @__PURE__ */ h("option", { value: "recorded" }, "已记录"), /* @__PURE__ */ h("option", { value: "pending" }, "待跟进"), /* @__PURE__ */ h("option", { value: "done" }, "已完成")))),
    !editing ? /* @__PURE__ */ h("div", { className: "xs-form-grid" }, /* @__PURE__ */ h(Field, { label: "发生时间", htmlFor: "xs-fu-occurred" }, /* @__PURE__ */ h(Input, { id: "xs-fu-occurred", type: "datetime-local", value: form.occurred_at, onChange: (e) => setForm((f) => ({ ...f, occurred_at: e.target.value })) })), /* @__PURE__ */ h(Field, { label: "关联联系人（可选）", htmlFor: "xs-fu-contact" }, /* @__PURE__ */ h(Select, { id: "xs-fu-contact", value: form.contact_id, onChange: (e) => setForm((f) => ({ ...f, contact_id: e.target.value })) }, /* @__PURE__ */ h("option", { value: "" }, "不指定"), (contacts || []).filter((c) => c.active !== false).map((c) => /* @__PURE__ */ h("option", { key: c.id, value: c.id }, c.name, c.is_primary ? "（主联系人）" : ""))))) : null,
    serverError ? /* @__PURE__ */ h(Notice, { tone: "danger", title: "保存失败" }, errorText(serverError), errorMeta(serverError) ? /* @__PURE__ */ h("div", { className: "xs-small xs-mono" }, errorMeta(serverError)) : null) : null
  );
}
function EditCustomerDrawer({ open, ctx, customer, users, onClose, onDone }) {
  const [form, setForm] = (0, import_react6.useState)({ name: "", uscc: "", industry: "", region: "", owner_id: "", source: "", notes: "" });
  const [errors, setErrors] = (0, import_react6.useState)({});
  const [serverError, setServerError] = (0, import_react6.useState)(null);
  const [busy, setBusy] = (0, import_react6.useState)(false);
  (0, import_react6.useEffect)(() => {
    if (!open || !customer) return;
    setErrors({});
    setServerError(null);
    setForm({
      name: customer.name || "",
      uscc: customer.uscc && !String(customer.uscc).includes("*") ? customer.uscc : "",
      industry: customer.industry || "",
      region: customer.region || "",
      owner_id: customer.owner_id || "",
      source: customer.source || "",
      notes: customer.notes || ""
    });
  }, [open, customer]);
  const submit = async () => {
    const errs = {};
    if (!form.name.trim()) errs.name = "客户名称必填";
    if (form.uscc && !/^[0-9A-HJ-NPQRTUWXY]{18}$/.test(form.uscc.trim().toUpperCase())) errs.uscc = "信用代码需为 18 位数字/大写字母";
    setErrors(errs);
    if (Object.keys(errs).length) return;
    setBusy(true);
    setServerError(null);
    try {
      const payload = {
        name: form.name.trim(),
        industry: form.industry.trim() || null,
        region: form.region.trim() || null,
        owner_id: form.owner_id || null,
        source: form.source.trim() || null,
        notes: form.notes.trim() || null,
        expected_version: customer.version_no
      };
      if (form.uscc && form.uscc.trim()) payload.uscc = form.uscc.trim().toUpperCase();
      const res = await api.updateCustomer(customer.id, payload);
      ctx.toast("success", "客户基本信息已更新");
      if (onDone) onDone(res || {});
    } catch (e) {
      if (e && e.status === 409 && e.code === "DUPLICATE_USCC") {
        setErrors({ uscc: "统一社会信用代码已存在" });
      } else if (e && e.status === 422 && Array.isArray(e.errors)) {
        const fe = {};
        e.errors.forEach((f) => {
          if (f && f.field) fe[f.field] = f.message || f.reason || "校验失败";
        });
        setErrors(fe);
      }
      setServerError(e);
    } finally {
      setBusy(false);
    }
  };
  return /* @__PURE__ */ h(
    Drawer,
    {
      open,
      title: "编辑基本信息",
      subtitle: "变更会记录版本、操作人与审计；不会覆盖历史方案引用。",
      icon: "edit",
      size: "md",
      onClose,
      footer: /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(Button, { onClick: onClose, disabled: busy }, "取消"), /* @__PURE__ */ h(Button, { variant: "primary", icon: "check", loading: busy, onClick: submit }, "保存修改"))
    },
    /* @__PURE__ */ h(Field, { label: "客户名称", htmlFor: "xs-ec-name", required: true, error: errors.name }, /* @__PURE__ */ h(Input, { id: "xs-ec-name", value: form.name, invalid: !!errors.name, onChange: (e) => setForm((f) => ({ ...f, name: e.target.value })), autoFocus: true })),
    /* @__PURE__ */ h(Field, { label: "统一社会信用代码", htmlFor: "xs-ec-uscc", error: errors.uscc, hint: customer && customer.uscc_masked && customer.uscc !== customer.uscc_masked ? `当前仅显示脱敏值：${customer.uscc_masked}` : void 0 }, /* @__PURE__ */ h(Input, { id: "xs-ec-uscc", value: form.uscc, invalid: !!errors.uscc, maxLength: 18, onChange: (e) => setForm((f) => ({ ...f, uscc: e.target.value.toUpperCase() })) })),
    /* @__PURE__ */ h("div", { className: "xs-form-grid" }, /* @__PURE__ */ h(Field, { label: "行业", htmlFor: "xs-ec-industry" }, /* @__PURE__ */ h(Input, { id: "xs-ec-industry", value: form.industry, onChange: (e) => setForm((f) => ({ ...f, industry: e.target.value })) })), /* @__PURE__ */ h(Field, { label: "地区", htmlFor: "xs-ec-region" }, /* @__PURE__ */ h(Input, { id: "xs-ec-region", value: form.region, onChange: (e) => setForm((f) => ({ ...f, region: e.target.value })) })), /* @__PURE__ */ h(Field, { label: "负责人", htmlFor: "xs-ec-owner" }, /* @__PURE__ */ h(Select, { id: "xs-ec-owner", value: form.owner_id, onChange: (e) => setForm((f) => ({ ...f, owner_id: e.target.value })) }, /* @__PURE__ */ h("option", { value: "" }, "未分配"), (users || []).map((u) => /* @__PURE__ */ h("option", { key: u.id, value: u.id }, u.name, u.role_label || u.role ? `（${u.role_label || ROLE_LABELS[u.role] || u.role}）` : "")), form.owner_id && !(users || []).some((u) => u.id === form.owner_id) ? /* @__PURE__ */ h("option", { value: form.owner_id }, form.owner_id) : null)), /* @__PURE__ */ h(Field, { label: "来源", htmlFor: "xs-ec-source" }, /* @__PURE__ */ h(Input, { id: "xs-ec-source", value: form.source, onChange: (e) => setForm((f) => ({ ...f, source: e.target.value })) }))),
    /* @__PURE__ */ h(Field, { label: "备注", htmlFor: "xs-ec-notes" }, /* @__PURE__ */ h(Textarea, { id: "xs-ec-notes", rows: 3, value: form.notes, onChange: (e) => setForm((f) => ({ ...f, notes: e.target.value })) })),
    serverError ? /* @__PURE__ */ h(Notice, { tone: "danger", title: "保存失败" }, errorText(serverError), errorMeta(serverError) ? /* @__PURE__ */ h("div", { className: "xs-small xs-mono" }, errorMeta(serverError)) : null) : null
  );
}
function CustomerDetailPage({ ctx, id }) {
  const res = useResource(() => api.customer(id), [id, ctx.pageNonce]);
  const data = res.data;
  const [dlg, setDlg] = (0, import_react6.useState)(null);
  const [contactDrawer, setContactDrawer] = (0, import_react6.useState)(null);
  const [followupDrawer, setFollowupDrawer] = (0, import_react6.useState)(null);
  const [editOpen, setEditOpen] = (0, import_react6.useState)(false);
  const [ownerUsers, setOwnerUsers] = (0, import_react6.useState)(ctx.users || []);
  (0, import_react6.useEffect)(() => {
    if (ctx.users && ctx.users.length) {
      setOwnerUsers(ctx.users);
    } else if (ctx.isAdmin) {
      api.users({ page_size: 100 }).then((d) => setOwnerUsers(listOf(d))).catch(() => {
      });
    }
  }, [ctx.users, ctx.isAdmin]);
  if (res.loading && !data) {
    return /* @__PURE__ */ h("div", { className: "xs-stack" }, /* @__PURE__ */ h(Skeleton, { width: 180, height: 14 }), /* @__PURE__ */ h(Skeleton, { width: "50%", height: 32 }), /* @__PURE__ */ h(Card, null, /* @__PURE__ */ h(LoadingBlock, { label: "正在加载客户详情", rows: 5 })));
  }
  if (res.error && !data) {
    return /* @__PURE__ */ h("div", { className: "xs-stack" }, /* @__PURE__ */ h(PageHeader, { eyebrow: "客户管理", title: "客户详情", back: { label: "返回客户列表", onClick: () => navigateTo("/customers") } }), /* @__PURE__ */ h(ErrorState, { error: res.error, title: "客户详情加载失败", onRetry: res.reload }));
  }
  if (!data) return null;
  const status = data.status;
  const readOnly = !!data.read_only || status === "archived" || status === "merged";
  const canWrite = ctx.can("customers.write");
  const canArchive = ctx.can("customers.archive");
  const canTransfer = ctx.can("customers.transfer");
  const canReq = ctx.can("requirements.write");
  const contacts = data.contacts || [];
  const followUps = data.follow_ups || [];
  const requirements = data.requirements || [];
  const now = Date.now();
  const onActionDone = (payload, type) => {
    setDlg(null);
    if (type === "merge" && payload && payload.id) {
      ctx.toast("success", "已跳转到合并后的主档客户");
      navigateTo(`/customers/${payload.id}`);
      return;
    }
    res.reload();
  };
  return /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(
    PageHeader,
    {
      eyebrow: `客户管理 / 客户档案${data.code ? ` · ${data.code}` : ""}`,
      title: data.name,
      description: /* @__PURE__ */ h("span", { className: "xs-row xs-row--tight" }, /* @__PURE__ */ h(StatusBadge, { map: CUSTOMER_STATUS, status, fallback: data.status_label }), /* @__PURE__ */ h("span", null, data.region || "未填地区"), /* @__PURE__ */ h("span", null, "·"), /* @__PURE__ */ h("span", null, data.industry || "未填行业"), /* @__PURE__ */ h("span", null, "·"), /* @__PURE__ */ h("span", null, "负责人 ", data.owner_name || "未分配")),
      back: { label: "返回客户列表", onClick: () => navigateTo("/customers") },
      actions: /* @__PURE__ */ h(Fragment, null, canReq && !readOnly ? /* @__PURE__ */ h("a", { className: "xs-btn xs-btn--primary", href: `#/requirements?customer=${encodeURIComponent(data.id)}&new=1` }, /* @__PURE__ */ h(Icon, { name: "plus", size: 16 }), /* @__PURE__ */ h("span", { className: "xs-btn__label" }, "新增需求")) : null, canWrite && !readOnly ? /* @__PURE__ */ h(Button, { icon: "message", onClick: () => setFollowupDrawer({}) }, "记录跟进") : null, canWrite && !readOnly ? /* @__PURE__ */ h(Button, { icon: "edit", onClick: () => setEditOpen(true) }, "编辑") : null, /* @__PURE__ */ h(
        ActionsMenu,
        {
          label: "客户更多操作",
          buttonLabel: "更多",
          items: [
            { label: "返回列表", icon: "arrowLeft", onClick: () => navigateTo("/customers") },
            { label: "刷新详情", icon: "refresh", onClick: res.reload },
            { divider: true },
            canArchive && !readOnly ? { label: "归档客户", icon: "archive", danger: true, onClick: () => setDlg({ type: "archive", customer: data }) } : { label: "归档客户", icon: "archive", disabled: true, hint: readOnly ? "已归档/已合并客户只读" : "需要客户归档权限" },
            canTransfer && !readOnly ? { label: "转移归属", icon: "transfer", onClick: () => setDlg({ type: "transfer", customer: data }) } : { label: "转移归属", icon: "transfer", disabled: true, hint: readOnly ? "已归档/已合并客户只读" : "需要客户转移权限" },
            ctx.isAdmin && !readOnly ? { label: "合并客户", icon: "merge", danger: true, onClick: () => setDlg({ type: "merge", customer: data }) } : { label: "合并客户", icon: "merge", disabled: true, hint: readOnly ? "已归档/已合并客户只读" : "仅管理员可合并" }
          ]
        }
      ))
    }
  ), readOnly ? /* @__PURE__ */ h("div", { style: { marginBottom: 16 } }, /* @__PURE__ */ h(Notice, { tone: "warning", title: status === "merged" ? "该客户已合并，记录只读" : "该客户已归档，记录只读" }, status === "merged" && data.merged_into && data.merged_into.id ? /* @__PURE__ */ h("span", null, "已并入 ", /* @__PURE__ */ h("a", { href: `#/customers/${data.merged_into.id}` }, data.merged_into.name), "。") : null, "历史联系人、跟进与需求引用仍保留；如需继续跟进，请在合并后的主档客户中操作，或由管理员处理恢复/转移。")) : null, data.merged_from ? /* @__PURE__ */ h("div", { style: { marginBottom: 16 } }, /* @__PURE__ */ h(Notice, { tone: "info", title: "该客户合并了其他客户" }, /* @__PURE__ */ h("span", null, "已合并来源：", data.merged_from.name || data.merged_from.id, data.merged_from.reason ? `；原因：${data.merged_from.reason}` : "", data.merged_from.merged_at ? `；时间：${fmtDateTime(data.merged_from.merged_at)}` : ""))) : null, /* @__PURE__ */ h("div", { className: "xs-detail-grid xs-detail-grid--2" }, /* @__PURE__ */ h("div", { className: "xs-stack" }, /* @__PURE__ */ h(
    Card,
    {
      title: `联系人（${contacts.filter((c) => c.active !== false).length} 位有效）`,
      subtitle: "主联系人用于默认联络；编辑在右侧抽屉完成。",
      actions: canWrite && !readOnly ? /* @__PURE__ */ h(Button, { size: "sm", icon: "plus", onClick: () => setContactDrawer({}) }, "添加联系人") : null
    },
    !contacts.length ? /* @__PURE__ */ h(
      EmptyState2,
      {
        icon: "user",
        title: "还没有联系人",
        description: "每个客户至少应保留一位有效联系人，用于默认联络与跟进关联。",
        action: canWrite && !readOnly ? /* @__PURE__ */ h(Button, { variant: "primary", icon: "plus", onClick: () => setContactDrawer({}) }, "添加联系人") : null,
        compact: true
      }
    ) : /* @__PURE__ */ h("div", { className: "xs-list" }, contacts.map((c) => /* @__PURE__ */ h("div", { className: "xs-list__item", key: c.id }, /* @__PURE__ */ h("span", { className: "xs-avatar xs-avatar--soft", style: { width: 36, height: 36 }, "aria-hidden": "true" }, String(c.name || "?").slice(0, 1)), /* @__PURE__ */ h("div", { className: "xs-list__main" }, /* @__PURE__ */ h("div", { className: "xs-list__title" }, c.name, c.is_primary && c.active !== false ? /* @__PURE__ */ h(Badge, { tone: "accent", className: "" }, "主联系人") : null, c.active === false ? /* @__PURE__ */ h(Badge, { tone: "neutral" }, "已停用") : null), /* @__PURE__ */ h("div", { className: "xs-list__meta" }, /* @__PURE__ */ h("span", null, c.role || "职位未填"), c.phone ? /* @__PURE__ */ h("span", null, /* @__PURE__ */ h(Icon, { name: "phone", size: 12 }), " ", c.phone) : null, c.email ? /* @__PURE__ */ h("span", null, /* @__PURE__ */ h(Icon, { name: "mail", size: 12 }), " ", c.email) : null)), canWrite && !readOnly ? /* @__PURE__ */ h("div", { className: "xs-list__side" }, /* @__PURE__ */ h(Button, { size: "sm", variant: "ghost", icon: "edit", onClick: () => setContactDrawer({ contact: c }) }, "编辑")) : null)))
  ), /* @__PURE__ */ h(
    Card,
    {
      title: `跟进记录（${followUps.length}）`,
      subtitle: "按发生时间倒序；待跟进且已超过计划时间会标记为逾期。",
      actions: canWrite && !readOnly ? /* @__PURE__ */ h(Button, { size: "sm", icon: "plus", onClick: () => setFollowupDrawer({}) }, "记录跟进") : null
    },
    !followUps.length ? /* @__PURE__ */ h(
      EmptyState2,
      {
        icon: "message",
        title: "还没有跟进记录",
        description: "记录每次沟通的渠道、摘要与下一步安排，形成可追溯的客户时间线。",
        action: canWrite && !readOnly ? /* @__PURE__ */ h(Button, { variant: "primary", icon: "plus", onClick: () => setFollowupDrawer({}) }, "记录跟进") : null,
        compact: true
      }
    ) : /* @__PURE__ */ h("ol", { className: "xs-timeline" }, followUps.map((f) => {
      const overdue = f.status === "pending" && f.next_action_at && new Date(f.next_action_at).getTime() < now;
      return /* @__PURE__ */ h("li", { className: cx("xs-timeline__item", overdue ? "xs-timeline__item--overdue" : f.status === "pending" ? "xs-timeline__item--active" : ""), key: f.id }, /* @__PURE__ */ h("div", { className: "xs-timeline__head" }, /* @__PURE__ */ h("div", { className: "xs-timeline__title" }, labelOf(CHANNEL_LABELS, f.channel, f.channel || "跟进"), " · ", f.contact_name || "未指定联系人", /* @__PURE__ */ h("span", { style: { marginLeft: 6 } }, /* @__PURE__ */ h(StatusBadge, { map: FOLLOWUP_STATUS, status: f.status, fallback: f.status_label })), overdue ? /* @__PURE__ */ h(Badge, { tone: "danger" }, "已逾期") : null), /* @__PURE__ */ h("div", { className: "xs-row xs-row--tight" }, /* @__PURE__ */ h("span", { className: "xs-timeline__time" }, fmtDateTime(f.occurred_at || f.created_at)), canWrite && !readOnly ? /* @__PURE__ */ h(Button, { size: "sm", variant: "ghost", icon: "edit", onClick: () => setFollowupDrawer({ followup: f }), "aria-label": "编辑跟进记录" }, "编辑") : null)), /* @__PURE__ */ h("div", { className: "xs-timeline__body" }, f.summary), /* @__PURE__ */ h("div", { className: "xs-timeline__meta" }, f.next_action ? /* @__PURE__ */ h("span", null, /* @__PURE__ */ h(Icon, { name: "arrowRight", size: 12 }), " 下一步：", f.next_action, f.next_action_at ? `（${fmtDateTime(f.next_action_at)}）` : "") : null, f.created_by_name ? /* @__PURE__ */ h("span", null, "记录人 ", f.created_by_name) : null));
    }))
  )), /* @__PURE__ */ h("div", { className: "xs-stack" }, /* @__PURE__ */ h(Card, { title: "基本信息", subtitle: `版本 v${data.version_no ?? 1} · 最近更新 ${fmtRelative(data.updated_at)}` }, /* @__PURE__ */ h(
    DetailList,
    {
      columns: 1,
      items: [
        { label: "客户名称", value: data.name },
        { label: "统一社会信用代码", value: data.uscc || data.uscc_masked || "—" },
        { label: "行业 / 地区", value: `${data.industry || "—"} / ${data.region || "—"}` },
        { label: "负责人", value: data.owner_name || data.owner_id || "未分配" },
        { label: "来源", value: data.source || "—" },
        { label: "创建时间", value: fmtDateTime(data.created_at) },
        { label: "最近更新", value: fmtDateTime(data.updated_at) },
        { label: "备注", value: data.notes || "—", wide: true }
      ]
    }
  )), /* @__PURE__ */ h(
    Card,
    {
      title: `历史需求与方案（${requirements.length}）`,
      actions: canReq && !readOnly ? /* @__PURE__ */ h("a", { className: "xs-btn xs-btn--ghost xs-btn--compact", href: `#/requirements?customer=${encodeURIComponent(data.id)}&new=1` }, "新增需求 ", /* @__PURE__ */ h(Icon, { name: "arrowRight", size: 13 })) : null
    },
    !requirements.length ? /* @__PURE__ */ h(
      EmptyState2,
      {
        icon: "file",
        title: "还没有历史需求",
        description: "从客户发起需求后，会在此汇总需求状态、版本与最新方案入口。",
        action: canReq && !readOnly ? /* @__PURE__ */ h("a", { className: "xs-btn xs-btn--primary", href: `#/requirements?customer=${encodeURIComponent(data.id)}&new=1` }, /* @__PURE__ */ h(Icon, { name: "plus", size: 16 }), " 新增需求") : null,
        compact: true
      }
    ) : /* @__PURE__ */ h("div", { className: "xs-list" }, requirements.map((r) => {
      const st = REQ_STATUS[r.status];
      const prog = Number(r.progress);
      const pct = isNaN(prog) ? null : prog <= 1 && prog > 0 ? Math.round(prog * 100) : Math.max(0, Math.min(100, Math.round(prog)));
      return /* @__PURE__ */ h("div", { className: "xs-list__item", key: r.id }, /* @__PURE__ */ h("div", { className: "xs-list__main" }, /* @__PURE__ */ h("div", { className: "xs-list__title" }, /* @__PURE__ */ h("a", { href: `#/requirements/${r.id}` }, r.title || r.code || "未命名需求")), /* @__PURE__ */ h("div", { className: "xs-list__meta" }, r.code ? /* @__PURE__ */ h("span", { className: "xs-mono" }, r.code) : null, /* @__PURE__ */ h(StatusBadge, { map: REQ_STATUS, status: r.status, fallback: r.status_label || st && st.label }), r.current_version ? /* @__PURE__ */ h("span", { className: "xs-tag" }, r.current_version) : null, r.route_code ? /* @__PURE__ */ h("span", { className: "xs-tag" }, r.route_code) : null, /* @__PURE__ */ h("span", null, fmtRelative(r.updated_at))), pct !== null ? /* @__PURE__ */ h(Progress, { value: pct, showValue: false, height: 4, className: "", style: { marginTop: 6 } }) : null, /* @__PURE__ */ h("div", { className: "xs-row", style: { marginTop: 6 } }, r.latest_scheme_id ? /* @__PURE__ */ h("a", { className: "xs-btn xs-btn--secondary xs-btn--compact", href: `#/requirements/${r.id}/solutions/${r.latest_scheme_id}` }, "查看方案") : null, /* @__PURE__ */ h("a", { className: "xs-btn xs-btn--ghost xs-btn--compact", href: `#/requirements/${r.id}` }, "查看需求"))));
    }))
  ))), /* @__PURE__ */ h(
    ContactDrawer,
    {
      open: !!contactDrawer,
      ctx,
      customerId: id,
      contact: contactDrawer && contactDrawer.contact,
      onClose: () => setContactDrawer(null),
      onDone: () => {
        setContactDrawer(null);
        res.reload();
      }
    }
  ), /* @__PURE__ */ h(
    FollowupDrawer,
    {
      open: !!followupDrawer,
      ctx,
      customerId: id,
      contacts,
      followup: followupDrawer && followupDrawer.followup,
      onClose: () => setFollowupDrawer(null),
      onDone: () => {
        setFollowupDrawer(null);
        res.reload();
      }
    }
  ), /* @__PURE__ */ h(
    EditCustomerDrawer,
    {
      open: editOpen,
      ctx,
      customer: data,
      users: ownerUsers,
      onClose: () => setEditOpen(false),
      onDone: () => {
        setEditOpen(false);
        res.reload();
      }
    }
  ), /* @__PURE__ */ h(CustomerActionDialogs, { ctx, action: dlg, onClose: () => setDlg(null), onDone: onActionDone }));
}
function CustomersPage({ ctx, mode = "list", id }) {
  if (mode === "new") return /* @__PURE__ */ h(CustomerNewPage, { ctx });
  if (mode === "detail") return /* @__PURE__ */ h(CustomerDetailPage, { ctx, id });
  return /* @__PURE__ */ h(CustomerListPage, { ctx });
}

// plugins/xiaosu-workbench/client/src/pages/RequirementsPage.jsx
var import_react8 = require("react");

// plugins/xiaosu-workbench/client/src/NewRequirementModal.jsx
var import_react7 = require("react");

// plugins/xiaosu-workbench/client/src/ProfileView.jsx
function parseProfile(detail) {
  let raw = detail && (detail.profile || detail.profile_draft || detail.profile_json || detail.profile_draft_json);
  if (typeof raw === "string") {
    try {
      raw = JSON.parse(raw);
    } catch (e) {
      raw = {};
    }
  }
  const p = raw && typeof raw === "object" ? { ...raw } : {};
  if (detail && Array.isArray(detail.gap_questions)) {
    p.gap_questions = detail.gap_questions;
  } else if (!Array.isArray(p.gap_questions) || !p.gap_questions.length) {
    const alt = detail && detail.profile && detail.profile.gap_questions;
    if (Array.isArray(alt)) p.gap_questions = alt;
  }
  if (!Array.isArray(p.constraints)) p.constraints = [];
  if (!Array.isArray(p.assumptions)) p.assumptions = [];
  if (!Array.isArray(p.unknowns)) p.unknowns = [];
  if (!Array.isArray(p.conflicts)) p.conflicts = [];
  if (!p.identity || typeof p.identity !== "object") p.identity = {};
  if (!Array.isArray(p.application_tags)) p.application_tags = [];
  if (!Array.isArray(p.notes)) p.notes = [];
  return p;
}
var RESOLVED = ["resolved", "answered", "skipped", "done", "closed"];
function openGaps(profile) {
  const list = profile && profile.gap_questions || [];
  return list.filter((g) => g && !RESOLVED.includes(String(g.status || "open")));
}
function gapAnswerValue(gap) {
  if (!gap) return "";
  const v = gap.value !== void 0 ? gap.value : gap.answer !== void 0 ? gap.answer : gap.answer_text !== void 0 ? gap.answer_text : gap.user_answer;
  return v === void 0 || v === null ? "" : String(v);
}
function constraintText(c, fallbackName) {
  if (c === null || c === void 0) return fallbackName || "";
  if (typeof c === "string") return c;
  const name = c.property_name || c.label || c.dimension || c.name || c.property_code || fallbackName || "约束";
  let val = "";
  if (c.display !== void 0 && c.display !== null && c.display !== "") val = String(c.display);
  else if (c.value_text !== void 0 && c.value_text !== null && c.value_text !== "") val = String(c.value_text);
  else if (c.text) val = String(c.text);
  else if (c.value_num !== void 0 && c.value_num !== null) val = `${c.operator || ""}${c.value_num}${c.unit || ""}`;
  else if (c.value !== void 0 && c.value !== null) val = `${c.operator || ""}${valueLabel(c.value)}${c.unit || ""}`;
  let cond = "";
  if (c.condition !== void 0 && c.condition !== null && c.condition !== "") {
    if (typeof c.condition === "string") cond = c.condition;
    else if (typeof c.condition === "object") {
      cond = Object.keys(c.condition).map((k) => {
        const v = c.condition[k];
        if (v === null || v === void 0 || v === "") return "";
        return typeof v === "object" ? `${k} ${JSON.stringify(v)}` : `${k} ${v}`;
      }).filter(Boolean).join("，");
    }
  } else if (c.condition_summary) cond = c.condition_summary;
  const std = c.test_standard || c.standard || c.method || "";
  let out = name;
  if (val) out += `：${val}`;
  const extra = [];
  if (cond) extra.push(cond);
  if (std) extra.push(std);
  if (extra.length) out += `（${extra.join(" · ")}）`;
  if (c.source && !["text", "user", "dialog", "clarify"].includes(String(c.source))) out += ` · 来源 ${c.source}`;
  return out;
}
function assumptionText(a, i) {
  if (!a) return "";
  if (typeof a === "string") return a;
  return a.statement || a.text || a.description || a.summary || a.assumption || a.label || `${a.dimension || a.field || "假设"}：${valueLabel(a.value !== void 0 ? a.value : a.default)}`;
}
function unknownText(u, i) {
  if (!u) return "";
  if (typeof u === "string") return u;
  return u.question || u.text || u.description || u.statement || u.dimension || u.label || `${u.field || "未知项"}尚未确认`;
}
function GapQuestions({ gaps, answers = {}, onChange, disabled = false, max = 3, title = "需要澄清的问题", highlight = false }) {
  const list = (gaps || []).slice(0, max);
  if (!list.length) return null;
  return /* @__PURE__ */ h("div", { className: "xs-gap-list" }, /* @__PURE__ */ h("div", { className: "xs-subsection__title" }, /* @__PURE__ */ h(Icon, { name: "message", size: 15 }), title, /* @__PURE__ */ h("span", { className: "xs-small xs-muted", style: { fontWeight: 400 } }, "最多 ", max, " 个高影响问题 · 已选 ", Object.keys(answers || {}).filter((k) => answers[k]).length, "/", list.length)), list.map((g, idx) => {
    const id = g.id || g.question_id || `gap-${idx}`;
    const value = answers[id] !== void 0 ? answers[id] : gapAnswerValue(g);
    const options = Array.isArray(g.options) ? g.options : [];
    const isCustom = !!value && !options.includes(value);
    return /* @__PURE__ */ h("div", { className: `xs-gap ${highlight ? "xs-gap--highlight" : ""}`, key: id }, /* @__PURE__ */ h("div", { className: "xs-gap__head" }, /* @__PURE__ */ h("span", { className: "xs-gap__num", "aria-hidden": "true" }, idx + 1), /* @__PURE__ */ h("div", { className: "xs-grow" }, /* @__PURE__ */ h("div", { className: "xs-gap__q" }, g.dimension ? /* @__PURE__ */ h("span", { className: "xs-tag" }, g.dimension) : null, " ", g.question || g.label || "请补充信息", g.blocking ? /* @__PURE__ */ h(Badge, { tone: "warning" }, "阻断 G0") : null), g.hint ? /* @__PURE__ */ h("div", { className: "xs-gap__hint" }, g.hint) : null)), options.length ? /* @__PURE__ */ h("div", { className: "xs-gap__options", role: "group", "aria-label": `${g.dimension || "问题"} 选项` }, options.map((opt) => /* @__PURE__ */ h(
      "button",
      {
        key: opt,
        type: "button",
        className: `xs-chip ${value === opt ? "xs-chip--selected" : ""}`,
        "aria-pressed": value === opt ? "true" : "false",
        disabled,
        onClick: () => !disabled && onChange && onChange(id, opt)
      },
      value === opt ? /* @__PURE__ */ h(Icon, { name: "check", size: 12 }) : null,
      opt
    ))) : null, onChange ? /* @__PURE__ */ h("div", { className: "xs-gap__free" }, /* @__PURE__ */ h("label", { className: "xs-sr-only", htmlFor: `xs-gap-free-${id}` }, g.dimension || "问题", " 自定义答复"), /* @__PURE__ */ h(
      "input",
      {
        id: `xs-gap-free-${id}`,
        className: "xs-input",
        type: "text",
        placeholder: options.length ? "或填写自己的答复（覆盖上方选项）" : "请填写答复",
        value: isCustom ? value : "",
        disabled,
        onChange: (e) => onChange && onChange(id, e.target.value)
      }
    )) : null, g.verification ? /* @__PURE__ */ h("div", { className: "xs-gap__verify" }, "验证提示：", g.verification) : null);
  }));
}
function ImageCandidates({ candidates, note = "相同外观不等于同一牌号；候选仅供参考，不会自动绑定产品，需人工确认。" }) {
  const list = Array.isArray(candidates) ? candidates : [];
  if (!list.length) return null;
  return /* @__PURE__ */ h("div", { className: "xs-image-candidates-wrap" }, /* @__PURE__ */ h("div", { className: "xs-subsection__title" }, /* @__PURE__ */ h(Icon, { name: "eye", size: 15 }), " 图片外观候选（Top-K · 待确认）", /* @__PURE__ */ h(Badge, { tone: "warning" }, "不自动绑定")), /* @__PURE__ */ h(Notice, { tone: "warning" }, note), /* @__PURE__ */ h("div", { className: "xs-image-candidates", style: { marginTop: 8 } }, list.map((c, i) => {
    const img = c.reference_image_url || c.content_url || c.image_url || c.thumbnail_url || c.reference_url || c.image;
    const url = img ? apiUrl(img) : "";
    const score = c.similarity !== void 0 ? c.similarity : c.score !== void 0 ? c.score : c.match_score;
    return /* @__PURE__ */ h("div", { className: "xs-image-candidate", key: c.id || c.product_id || i }, url ? /* @__PURE__ */ h("img", { src: url, alt: c.product_name || c.name || `参考图候选 ${i + 1}`, loading: "lazy" }) : /* @__PURE__ */ h("div", { className: "xs-image-candidate__noimg" }, "无参考图"), /* @__PURE__ */ h("div", { className: "xs-image-candidate__meta" }, /* @__PURE__ */ h("div", { className: "xs-strong" }, c.product_name || c.name || c.title || c.product_id || `候选 ${i + 1}`), score !== void 0 && score !== null ? /* @__PURE__ */ h("div", null, "相似度 ", /* @__PURE__ */ h("span", { className: "xs-mono" }, typeof score === "number" ? `${Math.round(score <= 1 ? score * 100 : score)}%` : score)) : null, c.differences || c.diff || c.note ? /* @__PURE__ */ h("div", null, "差异：", Array.isArray(c.differences) ? c.differences.join("；") : c.differences || c.diff || c.note) : null, /* @__PURE__ */ h("div", null, /* @__PURE__ */ h(Badge, { tone: "warning" }, c.status_label || c.confirmation_status || "待确认"))));
  })));
}
function ProfilePanel({ profile, detail, answers, onAnswer, disabled = false, showGaps = true, maxGaps = 3, highlightGapIds = [] }) {
  const p = profile || parseProfile(detail);
  const identity = p.identity || {};
  const identityRows = [
    ["物料/牌号", identity.material_name],
    ["供应商", identity.supplier],
    ["类别", identity.category],
    ["状态", identity.state],
    ["外观/颜色", identity.appearance],
    ["成型工艺", identity.process],
    ["应用", identity.applications],
    ["合规", Array.isArray(identity.compliance) ? identity.compliance.join("、") : identity.compliance]
  ].filter(([, v]) => v !== void 0 && v !== null && v !== "" && !(Array.isArray(v) && !v.length));
  const constraints = p.constraints || [];
  const assumptions = p.assumptions || [];
  const unknowns = p.unknowns || [];
  const gaps = openGaps(p);
  const conflicts = (p.conflicts || []).filter((c) => c && (c.status || "open") === "open");
  const candidates = p.image_candidates || detail && detail.image_candidates || [];
  const scenario = p.scenario || (p.application_tags || []).join(" / ");
  const hasAny = scenario || identityRows.length || constraints.length || assumptions.length || unknowns.length || gaps.length || (p.notes || []).length;
  return /* @__PURE__ */ h("div", { className: "xs-profile" }, conflicts.length ? /* @__PURE__ */ h(Notice, { tone: "warning", title: `有 ${conflicts.length} 项冲突待确认` }, conflicts.map((c, i) => /* @__PURE__ */ h("div", { key: i }, "· ", c.dimension || c.field || "冲突", "：", c.message || c.description || "存在多个候选值", Array.isArray(c.values) ? `（候选：${c.values.map((v) => typeof v === "object" ? v.value || v.text || JSON.stringify(v) : String(v)).join(" / ")}）` : ""))) : null, !hasAny ? /* @__PURE__ */ h(EmptyState2, { icon: "file", title: "尚未形成结构画像", description: "描述工况、颜色、性能、法规与成本等要求，或上传图片/文件后开始分析；助手会生成字段卡与澄清问题。", compact: true }) : /* @__PURE__ */ h("div", { className: "xs-stack xs-stack--sm" }, scenario || identityRows.length ? /* @__PURE__ */ h("div", { className: "xs-profile__block" }, /* @__PURE__ */ h("div", { className: "xs-profile__title" }, /* @__PURE__ */ h(Icon, { name: "layers", size: 15 }), " 场景与物料身份"), scenario ? /* @__PURE__ */ h("div", { className: "xs-profile__scenario" }, /* @__PURE__ */ h("span", { className: "xs-strong" }, "场景："), scenario, (p.application_tags || []).map((t) => /* @__PURE__ */ h("span", { className: "xs-tag", key: t }, t))) : null, identityRows.length ? /* @__PURE__ */ h("dl", { className: "xs-profile__grid" }, identityRows.map(([k, v]) => /* @__PURE__ */ h("div", { key: k }, /* @__PURE__ */ h("dt", null, k), /* @__PURE__ */ h("dd", null, Array.isArray(v) ? v.join("、") : String(v))))) : null) : null, constraints.length ? /* @__PURE__ */ h("div", { className: "xs-profile__block" }, /* @__PURE__ */ h("div", { className: "xs-profile__title" }, /* @__PURE__ */ h(Icon, { name: "shield", size: 15 }), " 已确认的硬约束（", constraints.length, "）", /* @__PURE__ */ h(Badge, { tone: "success" }, "已确认")), /* @__PURE__ */ h("ul", { className: "xs-profile__list" }, constraints.map((c, i) => /* @__PURE__ */ h("li", { key: c.id || i }, /* @__PURE__ */ h(Icon, { name: "check", size: 13 }), /* @__PURE__ */ h("span", null, constraintText(c)))))) : null, assumptions.length ? /* @__PURE__ */ h("div", { className: "xs-profile__block" }, /* @__PURE__ */ h("div", { className: "xs-profile__title" }, /* @__PURE__ */ h(Icon, { name: "info", size: 15 }), " 假设（", assumptions.length, "）", /* @__PURE__ */ h(Badge, { tone: "warning" }, "未确认 · 不写成已确认")), /* @__PURE__ */ h("ul", { className: "xs-profile__list" }, assumptions.map((a, i) => /* @__PURE__ */ h("li", { key: a.id || i }, /* @__PURE__ */ h(Icon, { name: "alert", size: 13 }), /* @__PURE__ */ h("span", null, assumptionText(a, i), a.confirmed ? /* @__PURE__ */ h(Badge, { tone: "accent" }, "已确认用于基线") : null))))) : null, unknowns.length ? /* @__PURE__ */ h("div", { className: "xs-profile__block" }, /* @__PURE__ */ h("div", { className: "xs-profile__title" }, /* @__PURE__ */ h(Icon, { name: "help", size: 15 }), " 未知/待确认（", unknowns.length, "）"), /* @__PURE__ */ h("ul", { className: "xs-profile__list" }, unknowns.map((u, i) => /* @__PURE__ */ h("li", { key: u.id || u.question_id || i }, /* @__PURE__ */ h(Icon, { name: "alert", size: 13 }), /* @__PURE__ */ h("span", null, unknownText(u, i)))))) : null, showGaps && gaps.length ? /* @__PURE__ */ h("div", { className: "xs-profile__block" }, onAnswer ? /* @__PURE__ */ h(GapQuestions, { gaps, answers, onChange: onAnswer, disabled, max: maxGaps, highlight: highlightGapIds.length > 0 }) : /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h("div", { className: "xs-profile__title" }, /* @__PURE__ */ h(Icon, { name: "message", size: 15 }), " 待澄清问题（", gaps.length, "）"), gaps.slice(0, maxGaps).map((g, i) => /* @__PURE__ */ h("div", { className: "xs-gap", key: g.id || i }, /* @__PURE__ */ h("div", { className: "xs-gap__q" }, g.blocking ? /* @__PURE__ */ h(Badge, { tone: "warning" }, "阻断 G0") : null, " ", g.question || g.label), g.hint ? /* @__PURE__ */ h("div", { className: "xs-gap__hint" }, g.hint) : null, Array.isArray(g.options) && g.options.length ? /* @__PURE__ */ h("div", { className: "xs-gap__hint" }, "可选：", g.options.join(" / ")) : null)))) : null, showGaps && !gaps.length && hasAny ? /* @__PURE__ */ h(Notice, { tone: "success" }, "当前没有待澄清的高影响缺口，可在核对画像后确认 G0 并生成方案。") : null, (p.notes || []).length ? /* @__PURE__ */ h("div", { className: "xs-profile__block" }, /* @__PURE__ */ h("div", { className: "xs-profile__title" }, "备注"), /* @__PURE__ */ h("ul", { className: "xs-profile__list" }, p.notes.map((n, i) => /* @__PURE__ */ h("li", { key: i }, /* @__PURE__ */ h(Icon, { name: "info", size: 13 }), /* @__PURE__ */ h("span", null, typeof n === "string" ? n : JSON.stringify(n)))))) : null, /* @__PURE__ */ h(ImageCandidates, { candidates })));
}

// plugins/xiaosu-workbench/client/src/NewRequirementModal.jsx
var FORM_DRAFT_KEY2 = "xiaosu.requirementFormDraft";
var LAST_DRAFT_KEY = "xiaosu.requirementDraft";
var ACCEPT = ".jpg,.jpeg,.png,.webp,.pdf,.docx,.xlsx,.csv";
var IMAGE_EXT = ["jpg", "jpeg", "png", "webp"];
var ALLOWED_EXT = ["jpg", "jpeg", "png", "webp", "pdf", "docx", "xlsx", "csv"];
var MAX_FILE_MB = 50;
function readLS2(key, fallback) {
  try {
    const raw = window.localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch (e) {
    return fallback;
  }
}
function writeLS2(key, value) {
  try {
    if (value === null || value === void 0) window.localStorage.removeItem(key);
    else window.localStorage.setItem(key, JSON.stringify(value));
  } catch (e) {
  }
}
function extOf(name) {
  const s = String(name || "");
  return s.includes(".") ? s.split(".").pop().toLowerCase() : "";
}
function reqIdOf(res) {
  if (!res || typeof res !== "object") return "";
  return res.id || res.requirement_id || res.requirement && res.requirement.id || res.item && res.item.id || "";
}
function schemeIdOf(res) {
  if (!res || typeof res !== "object") return "";
  return res.scheme_id || res.latest_scheme_id || res.current_scheme_id || res.scheme && res.scheme.id || res.current_scheme && res.current_scheme.id || (res.candidates !== void 0 || res.version_no !== void 0 || res.status !== void 0 ? res.id : "") || res.id || "";
}
function isAuthRequired(res, err) {
  const code = String(err && err.code || res && res.code || "");
  if (/EXTERNAL_AUTHORIZATION|AUTHORIZATION_REQUIRED|R3_|EXTERNAL_EXPLORATION/i.test(code)) return true;
  if (res && (res.authorization_required || res.requires_authorization || res.status === "authorization_required" || res.needs_authorization)) return true;
  if (err && err.status === 409 && /库外|授权|R3|外探索/.test(String(err.message || ""))) return true;
  return false;
}
function errorDetails(err) {
  if (!err) return [];
  if (Array.isArray(err.errors)) return err.errors;
  return [];
}
function messageText(m) {
  if (!m) return "";
  const c = m.content !== void 0 ? m.content : m.text !== void 0 ? m.text : m.message;
  if (typeof c === "string") return c;
  if (c && typeof c === "object") {
    return c.text || c.message || c.summary || c.content || "";
  }
  return m.summary || "";
}
function reportOf(scheme) {
  if (!scheme) return {};
  const r = scheme.report || scheme.report_info || scheme.latest_report || scheme.report_artifact || (Array.isArray(scheme.reports) && scheme.reports.length ? scheme.reports[scheme.reports.length - 1] : null) || {};
  return {
    ...r,
    inline_url: r.inline_url || r.view_url || r.html_url || r.url || scheme.report_inline_url || scheme.report_url || "",
    download_url: r.download_url || r.download_url_html || scheme.report_download_url || ""
  };
}
function withCacheBust(url, stamp) {
  if (!url) return "";
  const base = apiUrl(url);
  return `${base}${base.includes("?") ? "&" : "?"}_ts=${stamp}`;
}
function FileRow({ item, onRemove, onRetry, disabled }) {
  const isImage = item.isImage;
  const thumb = item.content_url ? apiUrl(item.content_url) : item.previewUrl;
  const statusTone = item.status === "error" ? "danger" : item.status === "uploaded" ? "success" : item.status === "uploading" ? "info" : "neutral";
  const statusLabel = item.status === "error" ? "上传失败" : item.status === "uploaded" ? item.parseLabel || "已上传解析" : item.status === "uploading" ? "上传中" : "待上传";
  const extracted = item.extracted_text || item.ocr_text || item.text || "";
  return /* @__PURE__ */ h("div", { className: "xs-file xs-file--upload" }, isImage && thumb ? /* @__PURE__ */ h("img", { className: "xs-file__thumb", src: thumb, alt: item.name ? `参考图 ${item.name}` : "参考图" }) : /* @__PURE__ */ h("span", { className: "xs-file__icon" }, /* @__PURE__ */ h(Icon, { name: "file", size: 16 })), /* @__PURE__ */ h("div", { className: "xs-file__main" }, /* @__PURE__ */ h("div", { className: "xs-file__name", title: item.name }, item.name), /* @__PURE__ */ h("div", { className: "xs-file__meta" }, /* @__PURE__ */ h("span", null, fmtBytes(item.size)), /* @__PURE__ */ h(Badge, { tone: statusTone }, statusLabel), item.parse_error ? /* @__PURE__ */ h("span", { style: { color: "var(--xs-color-danger)" } }, item.parse_error) : null, item.width && item.height ? /* @__PURE__ */ h("span", null, item.width, "×", item.height) : null), item.status === "uploading" ? /* @__PURE__ */ h("div", { style: { marginTop: 4 } }, /* @__PURE__ */ h(Progress, { value: item.progress || 0, showValue: false, height: 4, "aria-label": `${item.name} 上传进度` })) : null, item.status === "error" && item.error ? /* @__PURE__ */ h("div", { className: "xs-small", style: { color: "var(--xs-color-danger)", marginTop: 2 } }, item.error) : null, extracted ? /* @__PURE__ */ h("details", { className: "xs-candidate__details", style: { marginTop: 4 } }, /* @__PURE__ */ h("summary", null, "解析文本预览"), /* @__PURE__ */ h("div", { className: "xs-pre", style: { marginTop: 6, maxHeight: 140 } }, String(extracted).slice(0, 1200), String(extracted).length > 1200 ? "…" : "")) : null), /* @__PURE__ */ h("div", { className: "xs-row xs-row--tight" }, item.status === "error" ? /* @__PURE__ */ h(Button, { size: "sm", variant: "ghost", icon: "refresh", onClick: () => onRetry && onRetry(item), disabled }, "重试") : null, /* @__PURE__ */ h(Button, { size: "sm", variant: "ghost", icon: "close", "aria-label": `移除 ${item.name}`, onClick: () => onRemove && onRemove(item.id), disabled: disabled || item.status === "uploading" }, "移除")));
}
function NewRequirementModal({ ctx, open, onClose, initialCustomerId = "", initialRequirementId = "", onSaved, startInOutput = false }) {
  const [customers, setCustomers] = (0, import_react7.useState)([]);
  const [customersLoading, setCustomersLoading] = (0, import_react7.useState)(false);
  const [customersError, setCustomersError] = (0, import_react7.useState)(null);
  const [reqId, setReqId] = (0, import_react7.useState)("");
  const [customerId, setCustomerId] = (0, import_react7.useState)("");
  const [title, setTitle] = (0, import_react7.useState)("");
  const [description, setDescription] = (0, import_react7.useState)("");
  const [files, setFiles] = (0, import_react7.useState)([]);
  const [detail, setDetail] = (0, import_react7.useState)(null);
  const [profile, setProfile] = (0, import_react7.useState)(null);
  const [partWeight, setPartWeight] = (0, import_react7.useState)("");
  const [annualVolume, setAnnualVolume] = (0, import_react7.useState)("");
  const [answers, setAnswers] = (0, import_react7.useState)({});
  const [step, setStep] = (0, import_react7.useState)("form");
  const [scheme, setScheme] = (0, import_react7.useState)(null);
  const [baseline, setBaseline] = (0, import_react7.useState)(null);
  const [loadingDetail, setLoadingDetail] = (0, import_react7.useState)(false);
  const [busy, setBusy] = (0, import_react7.useState)("");
  const [error, setError] = (0, import_react7.useState)(null);
  const [r3, setR3] = (0, import_react7.useState)(null);
  const [r3Open, setR3Open] = (0, import_react7.useState)(false);
  const [restored, setRestored] = (0, import_react7.useState)(false);
  const [lastDraft, setLastDraft] = (0, import_react7.useState)(null);
  const [drag, setDrag] = (0, import_react7.useState)(false);
  const [touched, setTouched] = (0, import_react7.useState)({});
  const [reportStamp, setReportStamp] = (0, import_react7.useState)(() => Date.now());
  const inputRef = (0, import_react7.useRef)(null);
  const bodyRef = (0, import_react7.useRef)(null);
  const seqRef = (0, import_react7.useRef)(0);
  const idemRef = (0, import_react7.useRef)(null);
  const filesRef = (0, import_react7.useRef)([]);
  filesRef.current = files;
  const gaps = (0, import_react7.useMemo)(() => profile ? openGaps(profile) : [], [profile]);
  const hasScheme = !!(detail && (detail.latest_scheme_id || detail.current_scheme_id || detail.schemes && detail.schemes.length));
  const blockedByGaps = gaps.length > 0 && gaps.some((g) => g.blocking);
  const aa = detail && detail.allowed_actions || {};
  const canG0Action = aa.can_confirm_g0 !== void 0 ? aa.can_confirm_g0 : ctx.can("requirements.baseline");
  const roleCanGenerate = ctx.can("schemes.generate");
  const baselineBound = !!(baseline && (baseline.id || baseline.version_no || baseline.confirmed || baseline.baseline_id));
  const needG0 = !baselineBound || aa.can_confirm_g0 === true;
  const canProceed = roleCanGenerate && (needG0 ? canG0Action : true);
  const loadCustomers = (0, import_react7.useCallback)(() => {
    setCustomersLoading(true);
    setCustomersError(null);
    api.customers({ page_size: 100, status: "active" }).then((data) => setCustomers(listOf(data))).catch((e) => setCustomersError(e)).finally(() => setCustomersLoading(false));
  }, []);
  const applyDetail = (0, import_react7.useCallback)((d, opts = {}) => {
    if (!d) return;
    setDetail(d);
    const p = parseProfile(d);
    setProfile(p);
    if (p && p.part_weight_g !== void 0 && p.part_weight_g !== null) {
      setPartWeight((prev) => prev !== "" ? prev : String(p.part_weight_g));
    }
    if (p && p.annual_volume !== void 0 && p.annual_volume !== null) {
      setAnnualVolume((prev) => prev !== "" ? prev : String(p.annual_volume));
    }
    const sid = d.customer_id || d.customer && d.customer.id || "";
    if (sid) setCustomerId((prev) => prev || sid);
    if (d.title) setTitle((prev) => prev || d.title);
    if (d.description !== void 0 && d.description !== null) setDescription((prev) => prev || d.description);
    const serverFiles = (d.attachments || []).map((a) => ({
      id: `srv-${a.id || a.original_name}`,
      serverId: a.id,
      name: a.original_name || a.name || "附件",
      size: a.size || 0,
      status: a.parse_status === "error" ? "error" : "uploaded",
      parseLabel: a.parse_status === "error" ? "解析失败" : "已上传",
      error: a.parse_error || "",
      content_url: a.content_url || null,
      extracted_text: a.extracted_text || a.ocr_text || "",
      isImage: (a.mime || "").startsWith("image/") || IMAGE_EXT.includes(extOf(a.original_name || a.name)),
      progress: 100,
      server: true
    }));
    setFiles((prev) => {
      const localKept = prev.filter((f) => !f.server);
      const localNames = new Set(localKept.map((f) => f.name));
      return [...localKept, ...serverFiles.filter((f) => !localNames.has(f.name))];
    });
    const bls = d.baselines || d.baseline_versions || [];
    const currentBl = d.current_baseline || d.baseline || (Array.isArray(bls) && bls.length ? bls[bls.length - 1] : null);
    if (currentBl) setBaseline(currentBl);
    else if (d.current_baseline_id || d.baseline_id) setBaseline({ id: d.current_baseline_id || d.baseline_id });
    else if (d.g0_confirmed || d.baseline && d.baseline.confirmed) setBaseline(d.baseline || { confirmed: true });
    if (opts.step) setStep(opts.step);
  }, []);
  const loadDetail = (0, import_react7.useCallback)(
    async (id, opts = {}) => {
      if (!id) return null;
      setLoadingDetail(true);
      try {
        const d = await api.requirement(id);
        applyDetail(d, opts);
        return d;
      } catch (e) {
        throw e;
      } finally {
        setLoadingDetail(false);
      }
    },
    [applyDetail]
  );
  (0, import_react7.useEffect)(() => {
    if (!open) return;
    setError(null);
    setR3(null);
    setR3Open(false);
    setAnswers({});
    setTouched({});
    setScheme(null);
    setBaseline(null);
    setDetail(null);
    setProfile(null);
    setRestored(false);
    setReportStamp(Date.now());
    idemRef.current = null;
    loadCustomers();
    if (initialRequirementId) {
      setReqId(initialRequirementId);
      setTitle("");
      setDescription("");
      setCustomerId("");
      setFiles([]);
      setStep("clarify");
      loadDetail(initialRequirementId, { step: startInOutput ? "output" : "clarify" }).catch((e) => setError({ kind: "load", error: e }));
      return;
    }
    const resume = readLS2(LAST_DRAFT_KEY, null);
    setLastDraft(resume && resume.id ? resume : null);
    const saved = readLS2(FORM_DRAFT_KEY2, null);
    setReqId("");
    setFiles((prev) => {
      prev.forEach((f) => {
        if (f.previewUrl) {
          try {
            window.URL.revokeObjectURL(f.previewUrl);
          } catch (e) {
          }
        }
      });
      return [];
    });
    if (saved && (saved.description || saved.title || saved.customerId)) {
      setCustomerId(saved.customerId || initialCustomerId || "");
      setTitle(saved.title || "");
      setDescription(saved.description || "");
      setRestored(true);
    } else {
      setCustomerId(initialCustomerId || "");
      setTitle("");
      setDescription("");
    }
    setStep("form");
  }, [open, initialCustomerId, initialRequirementId]);
  (0, import_react7.useEffect)(() => {
    if (!open || reqId) return void 0;
    const t = window.setTimeout(() => {
      if (description || title || customerId && customerId !== (initialCustomerId || "")) {
        writeLS2(FORM_DRAFT_KEY2, { customerId, title, description, savedAt: (/* @__PURE__ */ new Date()).toISOString() });
      }
    }, 400);
    return () => window.clearTimeout(t);
  }, [open, reqId, customerId, title, description, initialCustomerId]);
  (0, import_react7.useEffect)(() => {
    if (!open) return;
    const t = window.setTimeout(() => {
      const root = bodyRef.current;
      if (!root) return;
      const target = root.querySelector("[data-step-focus]");
      if (target && target.focus) target.focus();
      else if (root.focus) root.focus();
    }, 60);
    return () => window.clearTimeout(t);
  }, [step, open]);
  (0, import_react7.useEffect)(
    () => () => {
      filesRef.current.forEach((f) => {
        if (f.previewUrl) {
          try {
            window.URL.revokeObjectURL(f.previewUrl);
          } catch (e) {
          }
        }
      });
    },
    []
  );
  const addFiles = (fileList) => {
    const arr = Array.from(fileList || []).filter(Boolean);
    if (!arr.length) return;
    const accepted = [];
    const rejected = [];
    arr.forEach((f) => {
      const ext = extOf(f.name);
      if (!ALLOWED_EXT.includes(ext)) {
        rejected.push(`${f.name}（不支持的类型）`);
        return;
      }
      if (f.size > MAX_FILE_MB * 1024 * 1024) {
        rejected.push(`${f.name}（超过 ${MAX_FILE_MB} MB）`);
        return;
      }
      if (f.size === 0) {
        rejected.push(`${f.name}（空文件）`);
        return;
      }
      accepted.push(f);
    });
    if (rejected.length) ctx.toast("warning", `以下文件未添加：${rejected.join("、")}`);
    if (!accepted.length) return;
    const items = accepted.map((f) => {
      const isImage = f.type && f.type.startsWith("image/");
      let previewUrl = "";
      if (isImage) {
        try {
          previewUrl = window.URL.createObjectURL(f);
        } catch (e) {
          previewUrl = "";
        }
      }
      return { id: `local-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`, file: f, name: f.name, size: f.size, isImage, previewUrl, status: "local", progress: 0, error: null, content_url: null };
    });
    setFiles((prev) => [...prev, ...items]);
    setTouched((t) => ({ ...t, files: true }));
    if (reqId) {
      items.forEach((it) => {
        uploadItem(it, reqId);
      });
    }
  };
  const patchFile = (id, patch2) => {
    setFiles((prev) => prev.map((f) => f.id === id ? { ...f, ...patch2 } : f));
  };
  const uploadItem = async (item, rid) => {
    const id = item.id;
    const target = rid || reqId;
    if (!target) return;
    patchFile(id, { status: "uploading", progress: 0, error: null });
    try {
      const res = await api.uploadAttachment(target, item.file || item.rawFile, (p) => patchFile(id, { progress: p }), genKey("attach"));
      const r = res && res.attachment ? res.attachment : res || {};
      const parseStatus = r.parse_status || r.status || "uploaded";
      const contentUrl = r.content_url || r.thumbnail_url || r.preview_url || null;
      patchFile(id, {
        status: parseStatus === "error" || r.error ? "error" : "uploaded",
        progress: 100,
        content_url: contentUrl,
        extracted_text: r.extracted_text || r.ocr_text || r.text || r.parse_text || "",
        parse_error: r.parse_error || r.error || "",
        parseLabel: parseStatus === "error" ? "解析失败" : parseStatus === "parsed_with_warnings" ? "已上传（有警告）" : "已上传",
        serverId: r.id || r.attachment_id || null,
        width: r.width || r.image_quality && r.image_quality.width || null,
        height: r.height || r.image_quality && r.image_quality.height || null
      });
      return { ok: true, response: r };
    } catch (e) {
      patchFile(id, { status: "error", error: `${errorText(e)}${errorMeta(e) ? `（${errorMeta(e)}）` : ""}` });
      return { ok: false, error: e };
    }
  };
  const retryUpload = (item) => {
    if (reqId) {
      if (item.file) uploadItem(item, reqId);
    } else {
      patchFile(item.id, { status: "local", error: null, progress: 0 });
    }
  };
  const removeFile = (id) => {
    setFiles((prev) => {
      const target = prev.find((f) => f.id === id);
      if (target && target.previewUrl) {
        try {
          window.URL.revokeObjectURL(target.previewUrl);
        } catch (e) {
        }
      }
      return prev.filter((f) => f.id !== id);
    });
  };
  const onPaste = (e) => {
    const items = e.clipboardData && e.clipboardData.files || [];
    if (items && items.length) {
      e.preventDefault();
      addFiles(items);
    }
  };
  const validateForm = () => {
    const errs = {};
    if (!customerId) errs.customer = "请选择客户";
    const desc = (description || "").trim();
    if (!desc && !files.length) errs.description = "请描述需求，或至少上传一张图片/一个文件";
    if (desc.length > 8e3) errs.description = "描述过长（最多 8000 字），可精简或拆分为附件";
    setTouched({ customer: true, description: true, files: true });
    return errs;
  };
  const autoTitle = () => {
    const desc = (description || "").trim();
    if (title.trim()) return title.trim().slice(0, 80);
    if (!desc) return files.length ? `需求（${files.length} 个附件）` : "未命名需求";
    const first = desc.split(/[\n。；;]/)[0].trim();
    return (first || desc).slice(0, 40);
  };
  const saveDraft = async (silent = false) => {
    if (reqId) {
      writeLS2(LAST_DRAFT_KEY, { id: reqId, title: title || detail && detail.title || "", customerId, savedAt: (/* @__PURE__ */ new Date()).toISOString() });
      if (!silent) ctx.toast("success", "需求草稿已保存（可在需求列表或详情继续澄清）");
      return true;
    }
    if (!customerId) {
      if (!silent) ctx.toast("warning", "保存草稿至少需要选择客户");
      return false;
    }
    if (!description.trim() && !files.length) {
      if (!silent) ctx.toast("warning", "请先填写需求描述或添加附件，再保存草稿");
      return false;
    }
    try {
      setBusy("save");
      if (!idemRef.current) idemRef.current = genKey("req");
      const res = await api.createRequirement({ customer_id: customerId, title: autoTitle(), description: description.trim() }, idemRef.current);
      const newId = reqIdOf(res);
      if (!newId) throw new Error("创建草稿失败：服务端未返回需求 ID");
      idemRef.current = null;
      setReqId(newId);
      setDetail(res);
      writeLS2(LAST_DRAFT_KEY, { id: newId, title: autoTitle(), customerId, savedAt: (/* @__PURE__ */ new Date()).toISOString() });
      writeLS2(FORM_DRAFT_KEY2, null);
      if (!silent) ctx.toast("success", "需求草稿已保存，可在需求列表或详情中继续澄清");
      if (onSaved) onSaved(newId);
      return true;
    } catch (e) {
      setError({ kind: "create", error: e });
      if (!silent) ctx.toast("error", `保存草稿失败：${errorText(e)}`, { error: e });
      return false;
    } finally {
      setBusy("");
    }
  };
  const startAnalyze = async () => {
    if (busy) return;
    const errs = validateForm();
    if (Object.keys(errs).length) {
      setError({ kind: "validation", message: Object.values(errs)[0], fields: errs });
      const el = document.getElementById(errs.customer ? "xs-req-customer" : "xs-req-desc");
      if (el && el.focus) el.focus();
      return;
    }
    setError(null);
    setBusy("analyze");
    let rid = reqId;
    try {
      if (!rid) {
        if (!idemRef.current) idemRef.current = genKey("req");
        const res = await api.createRequirement({ customer_id: customerId, title: autoTitle(), description: description.trim() }, idemRef.current);
        rid = reqIdOf(res);
        if (!rid) throw new Error("服务端未返回需求 ID");
        idemRef.current = null;
        setReqId(rid);
        writeLS2(LAST_DRAFT_KEY, { id: rid, title: autoTitle(), customerId, savedAt: (/* @__PURE__ */ new Date()).toISOString() });
        writeLS2(FORM_DRAFT_KEY2, null);
        if (onSaved) onSaved(rid);
      }
      const pending = filesRef.current.filter((f) => f.file && !f.server && f.status !== "uploaded");
      const failed = [];
      for (let i = 0; i < pending.length; i += 1) {
        const r = await uploadItem(pending[i], rid);
        if (r && !r.ok) failed.push(pending[i].name);
      }
      const analyzed = await api.analyzeRequirement(rid, {});
      try {
        const d = analyzed && analyzed.id ? analyzed : await api.requirement(rid);
        applyDetail(d, { step: "clarify" });
      } catch (e) {
        setStep("clarify");
        ctx.toast("warning", "画像已生成，但读取需求详情失败；请点击“刷新”重新加载");
      }
      setAnswers({});
      ctx.toast(failed.length ? "warning" : "success", failed.length ? `分析完成，但有 ${failed.length} 个附件上传失败，可重试` : "已生成需求画像，请核对并回答澄清问题");
    } catch (e) {
      setError({ kind: rid ? "analyze" : "create", error: e });
      ctx.toast("error", `分析失败：${errorText(e)}`, { error: e });
    } finally {
      setBusy("");
    }
  };
  const submitAnswers = async () => {
    if (busy || !reqId) return;
    const list = gaps.slice(0, 3);
    const payloadAnswers = [];
    list.forEach((g) => {
      const id = g.id || g.question_id;
      const val = answers[id] !== void 0 ? answers[id] : gapAnswerValue(g);
      if (id && String(val || "").trim()) payloadAnswers.push({ question_id: id, value: String(val).trim() });
    });
    if (!payloadAnswers.length) {
      setError({ kind: "answers", message: "请先选择或填写至少一个澄清问题的答复" });
      return;
    }
    setBusy("answers");
    setError(null);
    try {
      const answered = await api.answerDialogues(reqId, { message: "", answers: payloadAnswers, confirm_assumed: false });
      const d = answered && answered.id ? answered : await api.requirement(reqId);
      applyDetail(d);
      setAnswers({});
      ctx.toast("success", "澄清答复已保存，缺口已重新计算");
    } catch (e) {
      setError({ kind: "answers", error: e });
      ctx.toast("error", `提交答复失败：${errorText(e)}`, { error: e });
    } finally {
      setBusy("");
    }
  };
  const generateScheme = async (authorize = false) => {
    if (busy || !reqId) return;
    setBusy("confirm");
    setError(null);
    try {
      let bl = baseline;
      if (needG0) {
        try {
          const pw = Number(partWeight);
          const av = Number(annualVolume);
          const costProfile = {};
          if (partWeight !== "" && Number.isFinite(pw) && pw > 0) costProfile.part_weight_g = pw;
          if (annualVolume !== "" && Number.isFinite(av) && av > 0) costProfile.annual_volume = av;
          const g0Body = { confirmed: true, ...Object.keys(costProfile).length ? { profile: costProfile } : {} };
          const bres = await api.confirmBaseline(reqId, g0Body, genKey("baseline"));
          const b = bres && bres.baseline ? bres.baseline : bres && bres.g0_result ? { ...bres.g0_result, confirmed: true } : bres || {};
          bl = b;
          setBaseline(b);
        } catch (e) {
          setError({ kind: "baseline", error: e });
          if (onSaved) onSaved(reqId);
          if (e && (e.status === 409 || e.status === 422)) {
            try {
              const d = await api.requirement(reqId);
              applyDetail(d);
            } catch (e2) {
            }
          }
          ctx.toast("error", `G0 基线确认未通过：${errorText(e)}`, { error: e });
          return;
        }
      }
      let res;
      try {
        res = await api.generateScheme(reqId, authorize ? { authorize_external: true } : {}, genKey("scheme"));
      } catch (e) {
        if (isAuthRequired(null, e)) {
          setR3({ message: errorText(e), error: e });
          setR3Open(true);
          ctx.toast("warning", "需要授权库外探索（R3）后才能生成方案");
          return;
        }
        setError({ kind: "scheme", error: e });
        ctx.toast("error", `生成方案失败：${errorText(e)}`, { error: e });
        return;
      }
      if (isAuthRequired(res, null)) {
        setR3({ message: res && (res.message || res.detail || "该需求需要库外证据探索授权（R3）") || "需要授权", data: res });
        setR3Open(true);
        return;
      }
      let sid = schemeIdOf(res);
      let s = res && res.candidates ? res : null;
      if (sid) {
        try {
          const full = await api.scheme(sid);
          s = full && full.scheme ? full.scheme : full;
        } catch (e) {
          if (!s) s = res;
        }
      }
      if (!s || !sid) {
        try {
          const d = await api.requirement(reqId);
          applyDetail(d);
          sid = sid || d && (d.latest_scheme_id || d.current_scheme_id) || "";
          if (sid) {
            try {
              const full = await api.scheme(sid);
              s = full && full.scheme ? full.scheme : full;
            } catch (e) {
            }
          }
        } catch (e) {
        }
      }
      if (!s && !sid) {
        setError({ kind: "scheme", message: "方案生成请求已提交，但未返回方案版本。请稍后刷新需求详情，或重试生成。" });
        return;
      }
      setScheme(s || { id: sid });
      setReqId(reqId);
      setReportStamp(Date.now());
      setStep("output");
      writeLS2(LAST_DRAFT_KEY, null);
      if (onSaved) onSaved(reqId, sid);
      ctx.toast("success", "方案已生成，可在“Agent 输出”中预览报告");
    } finally {
      setBusy("");
    }
  };
  const authorizeR3 = async () => {
    setR3Open(false);
    await generateScheme(true);
  };
  const confirmAndGenerate = () => {
    if (busy) return;
    if (!canProceed) {
      ctx.toast("warning", "当前角色无生成方案权限（需要材料工程师/工艺工程师/管理员）；可继续澄清并保存草稿，由有权限的同事生成方案。");
      return;
    }
    if (blockedByGaps) {
      setError({ kind: "baseline", message: "仍有阻断性缺口尚未解决；请先回答澄清问题并提交，再确认 G0。", gaps: true });
      setTouched({ gaps: true });
      ctx.toast("warning", "仍有阻断性缺口，请先回答澄清问题");
      return;
    }
    generateScheme(false);
  };
  const refreshDetail = async () => {
    if (!reqId) return;
    setBusy("refresh");
    setError(null);
    try {
      const d = await api.requirement(reqId);
      applyDetail(d, { step: hasScheme && startInOutput ? "output" : void 0 });
      ctx.toast("success", "已刷新需求详情");
    } catch (e) {
      setError({ kind: "load", error: e });
    } finally {
      setBusy("");
    }
  };
  const goSchemeDetail = () => {
    const sid = scheme && scheme.id || detail && (detail.latest_scheme_id || detail.current_scheme_id) || "";
    if (!sid) {
      ctx.toast("warning", "尚未找到方案版本，请刷新后重试");
      return;
    }
    if (onSaved) onSaved(reqId, sid);
    onClose && onClose();
    navigateTo(`/requirements/${reqId}/solutions/${sid}`);
  };
  const openReport = (mode) => {
    const rep = reportOf(scheme);
    const url = rep.inline_url || rep.download_url || "";
    if (!url) {
      ctx.toast("warning", "报告链接尚未生成，请稍后重试");
      return;
    }
    let target = apiUrl(url);
    if (mode === "download" && !rep.download_url) target += `${target.includes("?") ? "&" : "?"}download=1`;
    else if (mode === "download" && rep.download_url) target = apiUrl(rep.download_url);
    try {
      window.open(target, "_blank", "noopener,noreferrer");
    } catch (e) {
      ctx.toast("error", "浏览器阻止了新窗口，请允许弹出窗口后重试");
    }
  };
  const dirty = step === "form" && !loadingDetail && (!!(description || "").trim() || !!(title || "").trim() || files.some((f) => !f.server));
  const titleText = initialRequirementId || reqId ? "继续澄清与生成方案" : "新增需求";
  const subtitle = reqId ? `需求 ${reqId}${detail && detail.title ? ` · ${detail.title}` : ""} · 附件、画像与澄清记录已保存` : "描述工况、颜色、性能、法规与成本等要求，或上传图片/文件；助手会生成结构化画像与最多 3 个澄清问题。";
  const errorBlock = error && error.kind !== "validation" ? /* @__PURE__ */ h("div", { style: { marginTop: 12 } }, error.kind === "load" ? /* @__PURE__ */ h(ErrorState, { error: error.error, title: "需求详情加载失败", onRetry: () => loadDetail(reqId).catch((e) => setError({ kind: "load", error: e })), compact: true }) : error.kind === "baseline" ? /* @__PURE__ */ h(Notice, { tone: "danger", title: "G0 基线确认未通过" }, error.error ? errorText(error.error) : error.message, error.error && errorMeta(error.error) ? /* @__PURE__ */ h("div", { className: "xs-small xs-mono" }, errorMeta(error.error)) : null, errorDetails(error.error || {}).length ? /* @__PURE__ */ h("ul", { className: "xs-small", style: { marginTop: 6 } }, errorDetails(error.error).slice(0, 6).map((f, i) => /* @__PURE__ */ h("li", { key: i }, "· ", f.field || "字段", "：", f.message || f.reason || "校验失败"))) : null, /* @__PURE__ */ h("div", { className: "xs-small", style: { marginTop: 6 } }, "未解决的缺口或冲突会阻止基线确认：请返回澄清步骤补齐（已填写内容不会丢失）。")) : error.kind === "analyze" ? /* @__PURE__ */ h(ErrorState, { error: error.error, title: "分析失败（需求与已上传附件已保存）", onRetry: startAnalyze, compact: true }) : error.kind === "answers" ? /* @__PURE__ */ h(ErrorState, { error: error.error, title: "提交答复失败", onRetry: submitAnswers, compact: true }) : error.kind === "scheme" ? /* @__PURE__ */ h(ErrorState, { error: error.error || error.message, title: "生成方案失败（G0 已确认）", onRetry: () => generateScheme(false), compact: true }) : error.kind === "create" ? /* @__PURE__ */ h(ErrorState, { error: error.error, title: "创建需求失败", onRetry: saveDraft, compact: true }) : /* @__PURE__ */ h(Notice, { tone: "danger" }, error.message || errorText(error.error))) : null;
  return /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(
    Modal,
    {
      open,
      title: titleText,
      subtitle,
      size: "wideMax",
      icon: "file",
      onClose,
      dirty,
      onSaveDraft: async () => saveDraft(true),
      className: "xs-req-modal",
      bodyClassName: "xs-req-modal__body"
    },
    /* @__PURE__ */ h("div", { ref: bodyRef, tabIndex: -1, onPaste, className: "xs-req-modal__inner" }, /* @__PURE__ */ h("ol", { className: "xs-req-steps", "aria-label": "需求处理步骤" }, /* @__PURE__ */ h("li", { className: cx(step === "form" ? "is-current" : step === "clarify" || step === "output" ? "is-done" : "") }, /* @__PURE__ */ h("span", { className: "xs-req-steps__num" }, step === "form" ? "1" : /* @__PURE__ */ h(Icon, { name: "check", size: 12 })), "描述需求与上传"), /* @__PURE__ */ h("li", { className: cx(step === "clarify" ? "is-current" : step === "output" ? "is-done" : "") }, /* @__PURE__ */ h("span", { className: "xs-req-steps__num" }, step === "output" ? /* @__PURE__ */ h(Icon, { name: "check", size: 12 }) : "2"), "结构化澄清与 G0"), /* @__PURE__ */ h("li", { className: cx(step === "output" ? "is-current" : "") }, /* @__PURE__ */ h("span", { className: "xs-req-steps__num" }, "3"), "生成方案与 Agent 输出")), loadingDetail ? /* @__PURE__ */ h(LoadingBlock, { label: "正在加载需求详情", rows: 4 }) : null, error && error.kind === "validation" && error.fields ? /* @__PURE__ */ h(Notice, { tone: "warning", title: "请先修正以下问题" }, Object.values(error.fields).join("；")) : null, !loadingDetail && restructuredRestoreNotice(restored), !loadingDetail && step === "form" && !reqId ? /* @__PURE__ */ h("div", { className: "xs-stack xs-stack--sm" }, lastDraft ? /* @__PURE__ */ h(
      Notice,
      {
        tone: "info",
        title: "上次保存的需求草稿",
        action: /* @__PURE__ */ h(
          Button,
          {
            size: "sm",
            icon: "arrowRight",
            onClick: () => {
              setStep("clarify");
              loadDetail(lastDraft.id, { step: "clarify" }).then(() => {
                setLastDraft(null);
                if (onSaved) onSaved(lastDraft.id);
              }).catch((e) => setError({ kind: "load", error: e }));
            }
          },
          "继续编辑：",
          lastDraft.title || lastDraft.id
        )
      },
      "已保存草稿于 ",
      fmtDateTime(lastDraft.savedAt),
      "。也可以忽略它，新建需求。"
    ) : null, /* @__PURE__ */ h(
      Field,
      {
        label: "客户",
        htmlFor: "xs-req-customer",
        required: true,
        error: touched.customer && !customerId ? "请选择客户" : "",
        hint: customersLoading ? "正在加载客户…" : customersError ? "客户列表加载失败，可重试" : "需求会继承客户归属与数据范围",
        action: customersError ? /* @__PURE__ */ h(Button, { size: "sm", variant: "ghost", icon: "refresh", onClick: loadCustomers }, "重试") : null
      },
      /* @__PURE__ */ h(
        Select,
        {
          id: "xs-req-customer",
          value: customerId,
          "data-autofocus": void 0,
          onChange: (e) => {
            setCustomerId(e.target.value);
            setError(null);
          },
          disabled: customersLoading
        },
        /* @__PURE__ */ h("option", { value: "" }, customersLoading ? "加载中…" : "请选择客户…"),
        customers.map((c) => /* @__PURE__ */ h("option", { key: c.id, value: c.id }, c.name, c.region ? `（${c.region}）` : "")),
        customerId && !customers.some((c) => c.id === customerId) ? /* @__PURE__ */ h("option", { value: customerId }, initialCustomerId && customerId === initialCustomerId ? "当前客户" : customerId) : null
      )
    ), customersError ? /* @__PURE__ */ h(ErrorState, { error: customersError, title: "客户列表加载失败", onRetry: loadCustomers, compact: true }) : null, !customersLoading && !customersError && !customers.length ? /* @__PURE__ */ h(Notice, { tone: "warning", title: "还没有可选客户" }, "请先 ", /* @__PURE__ */ h("a", { href: "#/customers/new" }, "新增客户"), "，再回到这里创建需求。也可以先在客户管理中创建客户并记录联系人。") : null, /* @__PURE__ */ h(Field, { label: "需求标题", htmlFor: "xs-req-title", hint: "可留空：将根据描述首句自动生成（最多 40 字），生成后仍可在此修改" }, /* @__PURE__ */ h(Input, { id: "xs-req-title", value: title, onChange: (e) => {
      setTitle(e.target.value);
      setError(null);
    }, placeholder: "例如：洗衣机门锁支架用无卤阻燃 PA66 方案", maxLength: 120 })), /* @__PURE__ */ h(
      Field,
      {
        label: "描述需求",
        htmlFor: "xs-req-desc",
        required: true,
        error: touched.description && !description.trim() && !files.length ? "请描述需求，或至少上传一张图片/一个文件" : "",
        hint: "建议包含：应用场景/部件、颜色、性能与测试条件、阻燃/法规要求、成本目标、成型工艺。描述越具体，画像与匹配越准确。"
      },
      /* @__PURE__ */ h(
        Textarea,
        {
          id: "xs-req-desc",
          "data-autofocus": "true",
          rows: 5,
          value: description,
          invalid: touched.description && !description.trim() && !files.length,
          onChange: (e) => {
            setDescription(e.target.value);
            setError(null);
          },
          placeholder: "例如：洗衣机门锁支架，85℃ 漂洗水，白色，无卤阻燃，耐热和延展性要好，注塑成型，符合 RoHS/REACH…"
        }
      )
    ), /* @__PURE__ */ h(
      "div",
      {
        className: cx("xs-dropzone", drag ? "is-drag" : ""),
        role: "button",
        tabIndex: 0,
        onClick: () => inputRef.current && inputRef.current.click(),
        onKeyDown: (e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            inputRef.current && inputRef.current.click();
          }
        },
        onDragOver: (e) => {
          e.preventDefault();
          setDrag(true);
        },
        onDragLeave: () => setDrag(false),
        onDrop: (e) => {
          e.preventDefault();
          setDrag(false);
          addFiles(e.dataTransfer && e.dataTransfer.files);
        }
      },
      /* @__PURE__ */ h(
        "input",
        {
          ref: inputRef,
          type: "file",
          multiple: true,
          accept: ACCEPT,
          onClick: (e) => e.stopPropagation(),
          onChange: (e) => {
            addFiles(e.target.files);
            e.target.value = "";
          },
          "aria-label": "选择要上传的图片或文件"
        }
      ),
      /* @__PURE__ */ h("span", { className: "xs-dropzone__title" }, /* @__PURE__ */ h(Icon, { name: "upload", size: 16 }), " 拖拽文件到此处，或", /* @__PURE__ */ h("span", { className: "xs-dropzone__btn" }, "点击选择")),
      /* @__PURE__ */ h("span", { className: "xs-dropzone__hint" }, "支持 JPG/PNG/WEBP/PDF/DOCX/XLSX/CSV（单个 ≤ ", MAX_FILE_MB, " MB）；也可直接粘贴截图（Ctrl/⌘+V）")
    ), files.length ? /* @__PURE__ */ h("div", { className: "xs-files" }, files.map((f) => /* @__PURE__ */ h(FileRow, { key: f.id, item: f, onRemove: removeFile, onRetry: retryUpload, disabled: busy === "analyze" }))) : null, /* @__PURE__ */ h(Notice, { tone: "info", title: "数据与边界" }, "上传的图片/文件仅用于需求澄清与方案生成；助手不会把未确认字段写成已确认，也不会在关键硬约束确认前推荐生产配方。可随时“保存草稿”，稍后继续。"), errorBlock) : null, !loadingDetail && step === "clarify" ? /* @__PURE__ */ h("div", { className: "xs-stack xs-stack--sm" }, /* @__PURE__ */ h("div", { className: "xs-row xs-row--between" }, /* @__PURE__ */ h("div", { className: "xs-row" }, /* @__PURE__ */ h(Badge, { tone: "info" }, detail && detail.code ? detail.code : reqId), detail && detail.status ? /* @__PURE__ */ h(StatusBadge, { map: REQ_STATUS, status: detail.status, fallback: detail.status_label }) : null, detail && detail.title ? /* @__PURE__ */ h("span", { className: "xs-strong" }, detail.title) : null, baseline && (baseline.id || baseline.version_no || baseline.confirmed) ? /* @__PURE__ */ h(Badge, { tone: "success", icon: "check" }, "G0 已确认", baseline.version_no ? ` · R${baseline.version_no}` : "") : /* @__PURE__ */ h(Badge, { tone: "warning" }, "G0 未确认")), /* @__PURE__ */ h("div", { className: "xs-row xs-row--tight" }, /* @__PURE__ */ h(Button, { size: "sm", icon: "refresh", onClick: refreshDetail, loading: busy === "refresh", disabled: !!busy }, "刷新"))), reqId && detail && detail.customer_name ? /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "客户：", /* @__PURE__ */ h("span", { className: "xs-strong" }, detail.customer_name), detail.description ? ` · ${String(detail.description).slice(0, 180)}${String(detail.description).length > 180 ? "…" : ""}` : "") : null, step === "clarify" ? /* @__PURE__ */ h("div", { className: "xs-stack xs-stack--sm" }, detail && detail.description && !profile ? /* @__PURE__ */ h("div", { className: "xs-annotation" }, /* @__PURE__ */ h("div", { className: "xs-annotation__meta" }, "需求描述"), /* @__PURE__ */ h("div", { style: { whiteSpace: "pre-wrap", overflowWrap: "anywhere" } }, detail.description)) : null, !profile ? /* @__PURE__ */ h(
      EmptyState,
      {
        icon: "sparkle",
        title: "尚未生成需求画像",
        description: "点击“开始分析”让助手提取字段、区分已确认/假设/未知，并生成最多 3 个关键澄清问题。",
        action: /* @__PURE__ */ h(Button, { variant: "primary", icon: "sparkle", loading: busy === "analyze", onClick: startAnalyze, disabled: !!busy }, "开始分析"),
        compact: true
      }
    ) : /* @__PURE__ */ h("div", { "data-step-focus": true, tabIndex: -1 }, /* @__PURE__ */ h(ProfilePanel, { profile, answers, onAnswer: (id, val) => setAnswers((a) => ({ ...a, [id]: val })), disabled: busy === "answers" || busy === "confirm", maxGaps: 3, highlightGapIds: touched.gaps ? gaps.map((g) => g.id) : [] })), profile && gaps.length ? /* @__PURE__ */ h("div", { className: "xs-row" }, /* @__PURE__ */ h(Button, { icon: "send", loading: busy === "answers", disabled: !!busy, onClick: submitAnswers }, "提交澄清答复"), /* @__PURE__ */ h("span", { className: "xs-small xs-muted" }, "答复后自动重新计算缺口；未解决的阻断性缺口会阻止 G0 基线确认。")) : null, files.filter((f) => !f.server).length ? /* @__PURE__ */ h("div", { className: "xs-files" }, files.filter((f) => !f.server).map((f) => /* @__PURE__ */ h(FileRow, { key: f.id, item: f, onRemove: removeFile, onRetry: retryUpload, disabled: !!busy }))) : null, detail && (detail.messages || []).length ? /* @__PURE__ */ h("details", { className: "xs-candidate__details", open: true }, /* @__PURE__ */ h("summary", null, "澄清对话记录（", detail.messages.length, "）"), /* @__PURE__ */ h("div", { className: "xs-chat", style: { marginTop: 8 } }, detail.messages.slice(-6).map((m, i) => {
      const role = m.role || m.sender || m.author_role || "assistant";
      const content = messageText(m);
      return /* @__PURE__ */ h("div", { key: m.id || i, className: `xs-msg ${role === "user" ? "xs-msg--user" : "xs-msg--assistant"}` }, /* @__PURE__ */ h("div", { className: "xs-msg__meta" }, role === "user" ? "我" : "小塑助手", " · ", fmtDateTime(m.created_at || m.time)), /* @__PURE__ */ h("div", { className: "xs-msg__content" }, content));
    }))) : null, detail && detail.analysis_error ? /* @__PURE__ */ h(Notice, { tone: "warning", title: "结构化解析未完全成功" }, "已展示可用的原始文本/部分字段；", detail.analysis_error) : null, profile && profile.parse_error ? /* @__PURE__ */ h(Notice, { tone: "warning", title: "结构化解析失败，已保留原文" }, String(profile.parse_error)) : null, !hasScheme ? /* @__PURE__ */ h("div", { className: "xs-req-confirm" }, /* @__PURE__ */ h("div", null, /* @__PURE__ */ h("div", { className: "xs-strong" }, "确认 G0 并生成方案"), /* @__PURE__ */ h("div", { className: "xs-small xs-muted", style: { marginTop: 2 } }, "G0 基准确认后不可变；将按画像运行 R1 现有产品推荐 / R2 同基体优化，必要时需要 R3 库外探索授权。未确认字段不会被当作已确认硬约束。"), /* @__PURE__ */ h("div", { className: "xs-row", style: { marginTop: 8, gap: 12, flexWrap: "wrap", alignItems: "flex-end" } }, /* @__PURE__ */ h(Field, { label: "单件重量（g，可选）", htmlFor: "xs-req-weight", hint: "用于单件成本估算" }, /* @__PURE__ */ h(
      Input,
      {
        id: "xs-req-weight",
        type: "number",
        min: "0",
        step: "0.1",
        style: { width: 130 },
        value: partWeight,
        onChange: (e) => setPartWeight(e.target.value),
        placeholder: "如 460"
      }
    )), /* @__PURE__ */ h(Field, { label: "年用量（件，可选）", htmlFor: "xs-req-volume", hint: "用于年采购量参考" }, /* @__PURE__ */ h(
      Input,
      {
        id: "xs-req-volume",
        type: "number",
        min: "0",
        step: "1000",
        style: { width: 150 },
        value: annualVolume,
        onChange: (e) => setAnnualVolume(e.target.value),
        placeholder: "如 500000"
      }
    ))), blockedByGaps ? /* @__PURE__ */ h("div", { className: "xs-small", style: { color: "var(--xs-color-warning)", marginTop: 4 } }, /* @__PURE__ */ h(Icon, { name: "alert", size: 12 }), " 还有 ", gaps.filter((g) => g.blocking).length, " 个阻断性缺口待回答。") : null, !canProceed ? /* @__PURE__ */ h("div", { className: "xs-small xs-muted", style: { marginTop: 4 } }, /* @__PURE__ */ h(Icon, { name: "lock", size: 12 }), " 当前角色无生成方案权限（需要材料/工艺工程师或管理员）；可以先澄清并保存草稿。") : null), /* @__PURE__ */ h(Button, { variant: "primary", icon: "sparkle", loading: busy === "confirm", disabled: !!busy || !profile || !canProceed, onClick: confirmAndGenerate }, needG0 ? "确认 G0 并生成方案" : "生成方案")) : /* @__PURE__ */ h(Notice, { tone: "success", title: "该需求已有方案版本" }, /* @__PURE__ */ h("div", { className: "xs-row" }, /* @__PURE__ */ h(Button, { variant: "primary", icon: "file", onClick: () => navigateTo(`/requirements/${reqId}/solutions/${detail.latest_scheme_id || detail.current_scheme_id || (detail.schemes && detail.schemes.length ? detail.schemes[detail.schemes.length - 1].id : "")}`) }, "查看最新方案"), /* @__PURE__ */ h(Button, { onClick: () => navigateTo(`/requirements/${reqId}`) }, "返回需求详情"))), errorBlock) : null) : null, !loadingDetail && step === "output" ? /* @__PURE__ */ h("div", { className: "xs-stack xs-stack--sm" }, /* @__PURE__ */ h("div", { className: "xs-req-success", role: "status" }, /* @__PURE__ */ h("span", { className: "xs-req-success__icon", "aria-hidden": "true" }, /* @__PURE__ */ h(Icon, { name: "checkCircle", size: 22 })), /* @__PURE__ */ h("div", { className: "xs-grow" }, /* @__PURE__ */ h("div", { className: "xs-strong" }, "方案已生成 · Agent 输出"), /* @__PURE__ */ h("div", { className: "xs-small xs-muted", style: { marginTop: 2 } }, scheme && scheme.version_no ? `方案 V${scheme.version_no}` : scheme && scheme.code ? scheme.code : "新方案版本", scheme && scheme.status ? ` · ${SCHEME_STATUS[scheme.status] && SCHEME_STATUS[scheme.status].label || scheme.status}` : "", scheme && scheme.route_code ? ` · 路线 ${scheme.route_code}` : "", scheme && (scheme.confidence !== void 0 && scheme.confidence !== null) ? ` · 可信度 ${typeof scheme.confidence === "number" ? scheme.confidence <= 1 ? `${Math.round(scheme.confidence * 100)}%` : scheme.confidence : scheme.confidence}` : ""), /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "旧版本保留只读；后续反馈/评审将生成新版本，不覆盖本版本。")), /* @__PURE__ */ h(StatusBadge, { map: SCHEME_STATUS, status: scheme && scheme.status, fallback: scheme && scheme.status_label })), scheme && Array.isArray(scheme.candidates) && scheme.candidates.length ? /* @__PURE__ */ h("div", { className: "xs-row xs-row--between" }, /* @__PURE__ */ h("div", { className: "xs-strong" }, "候选速览（", scheme.candidates.length, "）"), /* @__PURE__ */ h("a", { className: "xs-btn xs-btn--ghost xs-btn--compact", href: `#/requirements/${reqId}/solutions/${scheme && scheme.id || detail && (detail.latest_scheme_id || detail.current_scheme_id) || ""}`, onClick: (e) => {
      e.preventDefault();
      goSchemeDetail();
    } }, "查看方案详情 ", /* @__PURE__ */ h(Icon, { name: "arrowRight", size: 14 }))) : null, scheme && Array.isArray(scheme.candidates) && scheme.candidates.length ? /* @__PURE__ */ h("div", { className: "xs-col xs-col--tight" }, scheme.candidates.slice(0, 5).map((c, i) => /* @__PURE__ */ h("div", { className: "xs-annotation", key: c.id || c.rank || i }, /* @__PURE__ */ h("div", { className: "xs-annotation__meta" }, /* @__PURE__ */ h("span", { className: "xs-strong", style: { color: "var(--xs-color-text-primary)" } }, "#", c.rank || i + 1, " ", c.title || c.name || c.product_name || "候选方案"), c.route_code || c.route ? /* @__PURE__ */ h(Badge, { tone: "info" }, c.route_code || c.route) : null, c.match_score !== void 0 && c.match_score !== null ? /* @__PURE__ */ h(Badge, { tone: "neutral" }, "匹配 ", typeof c.match_score === "number" ? Math.round(c.match_score <= 1 ? c.match_score * 100 : c.match_score) : c.match_score) : null, c.gap_count !== void 0 && c.gap_count !== null ? /* @__PURE__ */ h(Badge, { tone: c.gap_count > 0 ? "warning" : "success" }, "缺口 ", c.gap_count) : null), c.summary || c.rationale ? /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, c.summary || c.rationale) : null))) : null, /* @__PURE__ */ h(
      ReportPreview,
      {
        src: scheme ? withCacheBust(reportOf(scheme).inline_url, reportStamp) : "",
        title: "Agent 输出 · HTML 报告预览",
        height: 420,
        onOpen: () => openReport("open"),
        onDownload: () => openReport("download"),
        onRetry: () => setReportStamp(Date.now()),
        note: "报告在沙箱 iframe 中只读预览（不开启同源与脚本权限）；如需打印或完整交互，请使用“新窗口打开”或下载。报告由服务端生成，旧版本可回放。",
        emptyText: scheme ? "报告尚未生成或未返回预览地址" : "正在获取方案报告"
      }
    ), !reportOf(scheme || {}).inline_url ? /* @__PURE__ */ h(Notice, { tone: "info", title: "报告预览暂不可用" }, "方案已生成但尚未返回报告预览地址；可点击“查看方案详情”查看方案内容，或在方案详情页重试生成报告。") : null, /* @__PURE__ */ h("div", { className: "xs-row xs-row--between" }, /* @__PURE__ */ h("div", { className: "xs-row" }, /* @__PURE__ */ h(Button, { icon: "external", onClick: () => openReport("open"), disabled: !reportOf(scheme || {}).inline_url }, "新窗口打开"), /* @__PURE__ */ h(Button, { icon: "download", onClick: () => openReport("download"), disabled: !reportOf(scheme || {}).inline_url }, "下载报告")), errorBlock)) : null, !loadingDetail && step !== "output" && errorBlock && step === "form" ? null : null)
  ), /* @__PURE__ */ h(
    Modal,
    {
      open: r3Open,
      title: "需要授权库外探索（R3）",
      subtitle: "当前知识库与产品库证据不足以形成推荐，系统不会编造数值或引用",
      size: "confirm",
      icon: "shield",
      onClose: () => setR3Open(false),
      footer: /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(Button, { onClick: () => setR3Open(false) }, "暂不授权，返回"), /* @__PURE__ */ h(Button, { variant: "primary", icon: "shield", loading: busy === "confirm", onClick: authorizeR3 }, "授权库外探索并重试"))
    },
    /* @__PURE__ */ h("div", { className: "xs-stack xs-stack--sm" }, /* @__PURE__ */ h(Notice, { tone: "warning", title: "为什么需要授权" }, "R3 会在公开文献/专利/标准等库外来源中检索证据，并标注「库外待验证」。这类结果只作为探索线索，不是生产配方或合规结论；未经授权的 R3 不会自动执行。"), /* @__PURE__ */ h("p", { className: "xs-muted" }, "授权后，系统会以 ", /* @__PURE__ */ h("code", { className: "xs-code" }, "{authorize_external: true}"), " 重新生成方案；若仍无足够证据，会如实返回证据不足，而不是降低硬门槛或编造数值。"), r3 && r3.message ? /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "服务端说明：", r3.message) : null, /* @__PURE__ */ h("p", { className: "xs-small xs-muted" }, "已确认的 G0 基线保持不变；此次授权只作用于本次方案生成，不改变后续默认设置。"))
  ));
}
function restructuredRestoreNotice(restored) {
  if (!restored) return null;
  return /* @__PURE__ */ h("div", { style: { marginBottom: 8 } }, /* @__PURE__ */ h(Notice, { tone: "info", title: "已恢复本机需求草稿" }, "已恢复上次未提交的需求描述与客户选择（附件与对话不会从浏览器恢复；如已保存到服务端，请从“上次保存的需求草稿”继续）。"));
}

// plugins/xiaosu-workbench/client/src/pages/RequirementsPage.jsx
var ACTIVE_STATUSES = ["received", "clarifying", "baseline_confirmed", "matching", "optimizing", "researching", "recommending", "verifying", "awaiting_confirm", "feedback_triage", "needs_evidence", "failed"];
var STATUS_OPTIONS = [
  ["", "全部状态"],
  ["active", "进行中（不含已交付/归档/取消）"],
  ["received", "草稿"],
  ["clarifying", "对话澄清"],
  ["baseline_confirmed", "G0 已确认"],
  ["matching", "产品匹配"],
  ["optimizing", "R2 同基体优化"],
  ["researching", "R3 库外探索"],
  ["recommending", "R1 现有产品推荐"],
  ["verifying", "证据校核"],
  ["awaiting_confirm", "待评审"],
  ["feedback_triage", "反馈分诊"],
  ["delivered", "已封存/交付"],
  ["needs_evidence", "证据不足"],
  ["failed", "失败"],
  ["cancelled", "已取消"],
  ["archived", "已归档"]
];
var ROUTE_OPTIONS = [
  ["", "全部路线"],
  ["R1", "R1 现有产品推荐"],
  ["R2", "R2 同基体优化"],
  ["R3", "R3 库外探索"]
];
function normProgress2(v) {
  const n = Number(v);
  if (v === null || v === void 0 || v === "" || isNaN(n)) return 0;
  return n <= 1 && n > 0 ? Math.round(n * 100) : Math.max(0, Math.min(100, Math.round(n)));
}
function messageText2(m) {
  if (!m) return "";
  const c = m.content !== void 0 ? m.content : m.text !== void 0 ? m.text : m.message;
  if (typeof c === "string") return c;
  if (c && typeof c === "object") return c.text || c.message || c.summary || c.content || JSON.stringify(c);
  return m.summary || "";
}
function currentSchemeId(r) {
  if (!r) return "";
  return r.latest_scheme_id || r.current_scheme_id || r.scheme_id || r.latest_scheme && r.latest_scheme.id || "";
}
function RequirementsPage({ ctx }) {
  const defaults = (0, import_react8.useMemo)(
    () => ({ customer: "", q: "", from: "", to: "", date_field: "updated", status: "", route: "", owner: "", page: 1, page_size: 20, sort: "-updated_at" }),
    []
  );
  const [q, setQuery] = useQueryParams(defaults, ctx.route, "/requirements");
  const [draft, setDraft] = (0, import_react8.useState)(() => ({ q: q.q || "", customer: q.customer || "", from: q.from || "", to: q.to || "", date_field: q.date_field || "updated", status: q.status || "", route: q.route || "", owner: q.owner || "" }));
  const [advanced, setAdvanced] = (0, import_react8.useState)(!!(q.status || q.route || q.owner));
  const [modal, setModal] = (0, import_react8.useState)(null);
  const isAdmin = ctx.isAdmin;
  const canWrite = ctx.can("requirements.write");
  (0, import_react8.useEffect)(() => {
    setDraft({ q: q.q || "", customer: q.customer || "", from: q.from || "", to: q.to || "", date_field: q.date_field || "updated", status: q.status || "", route: q.route || "", owner: q.owner || "" });
  }, [q.q, q.customer, q.from, q.to, q.date_field, q.status, q.route, q.owner]);
  const wantNew = ctx.route.query.new === "1";
  (0, import_react8.useEffect)(() => {
    if (wantNew) {
      setModal({ customerId: ctx.route.query.customer || "", key: `new-${Date.now()}` });
      setQuery({ new: "" }, { resetPage: false });
    }
  }, [wantNew, ctx.route.query.customer]);
  const customersRes = useResource(() => api.customers({ page_size: 100, status: "active" }), [ctx.pageNonce]);
  const customerOptions = (0, import_react8.useMemo)(() => listOf(customersRes.data), [customersRes.data]);
  const load = (0, import_react8.useCallback)(async () => {
    const params = {
      q: q.q || void 0,
      customer_id: q.customer || void 0,
      date_from: q.from || void 0,
      date_to: q.to || void 0,
      date_field: q.date_field === "created" ? "created_at" : "updated_at",
      route: q.route || void 0,
      owner_id: q.owner || void 0,
      sort: q.sort || "-updated_at",
      page: q.page,
      page_size: q.page_size
    };
    if (q.status === "active") {
      const data = await api.requirements({ ...params, status: void 0, page: 1, page_size: 100 });
      const all = listOf(data).filter((r) => ACTIVE_STATUSES.includes(r.status));
      const pageSize = Number(q.page_size) || 20;
      const page = Math.max(1, Number(q.page) || 1);
      return { items: all.slice((page - 1) * pageSize, page * pageSize), total: all.length, page, page_size: pageSize, _clientFiltered: true };
    }
    return api.requirements({ ...params, status: q.status || void 0 });
  }, [q.q, q.customer, q.from, q.to, q.date_field, q.status, q.route, q.owner, q.sort, q.page, q.page_size]);
  const res = useResource(load, [q.q, q.customer, q.from, q.to, q.date_field, q.status, q.route, q.owner, q.sort, q.page, q.page_size, ctx.pageNonce]);
  const items = listOf(res.data);
  const total = totalOf(res.data, items);
  const loading = res.loading && !res.data;
  const hasFilters = !!(q.q || q.customer || q.from || q.to || q.status || q.route || q.owner);
  const apply2 = () => {
    const next = { ...draft };
    if (next.from && next.to && next.from > next.to) {
      ctx.toast("warning", "开始日期不能晚于结束日期");
      return;
    }
    setQuery({ ...next, page: 1 });
  };
  const reset = () => {
    const empty = { q: "", customer: "", from: "", to: "", date_field: "updated", status: "", route: "", owner: "" };
    setDraft(empty);
    setQuery({ ...empty, page: 1 });
  };
  const ownerOptions = (0, import_react8.useMemo)(() => {
    const map = /* @__PURE__ */ new Map();
    if (ctx.users && ctx.users.length) ctx.users.forEach((u) => map.set(u.id, u.name));
    if (ctx.me) map.set(ctx.me.id, `${ctx.me.name}（本人）`);
    return Array.from(map.entries()).map(([id, name]) => ({ id, name }));
  }, [ctx.users, ctx.me]);
  const openNew = () => setModal({ customerId: ctx.route.query.customer || "", key: `new-${Date.now()}` });
  const closeModal = () => {
    setModal(null);
    res.reload();
  };
  const sortBtn = (field, label) => {
    const sm = sortMeta(q.sort, field);
    const toggle = () => {
      const dir = sm.dir === "asc" ? "desc" : "asc";
      setQuery({ sort: `${field}_${dir}`, page: 1 });
    };
    return /* @__PURE__ */ h(Th, { sort: sm, onSort: toggle }, label);
  };
  return /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(
    PageHeader,
    {
      eyebrow: "需求及方案管理",
      title: "需求及方案",
      description: "从需求澄清、G0 基线到方案生成与评审：所有筛选、排序与分页都写入地址栏，刷新/返回可恢复。",
      actions: canWrite ? /* @__PURE__ */ h(Button, { variant: "primary", icon: "plus", onClick: openNew }, "新增需求") : /* @__PURE__ */ h(Badge, { tone: "neutral", icon: "lock" }, "当前角色只读")
    }
  ), /* @__PURE__ */ h("div", { className: "xs-filterbar", role: "search", "aria-label": "筛选需求" }, /* @__PURE__ */ h("div", { className: "xs-filterbar__item xs-filterbar__item--grow" }, /* @__PURE__ */ h("label", { htmlFor: "xs-req-q" }, "关键词"), /* @__PURE__ */ h(
    Input,
    {
      id: "xs-req-q",
      type: "search",
      placeholder: "标题 / 描述 / 需求编号",
      value: draft.q,
      onChange: (e) => setDraft((d) => ({ ...d, q: e.target.value })),
      onKeyDown: (e) => {
        if (e.key === "Enter") {
          e.preventDefault();
          apply2();
        }
      }
    }
  )), /* @__PURE__ */ h("div", { className: "xs-filterbar__item" }, /* @__PURE__ */ h("label", { htmlFor: "xs-req-customer" }, "客户"), /* @__PURE__ */ h(Select, { id: "xs-req-customer", value: draft.customer, onChange: (e) => setDraft((d) => ({ ...d, customer: e.target.value })) }, /* @__PURE__ */ h("option", { value: "" }, "全部客户"), customerOptions.map((c) => /* @__PURE__ */ h("option", { key: c.id, value: c.id }, c.name)), draft.customer && !customerOptions.some((c) => c.id === draft.customer) ? /* @__PURE__ */ h("option", { value: draft.customer }, "当前客户（", draft.customer, "）") : null)), /* @__PURE__ */ h("div", { className: "xs-filterbar__item" }, /* @__PURE__ */ h("label", { htmlFor: "xs-req-from" }, "开始日期"), /* @__PURE__ */ h(Input, { id: "xs-req-from", type: "date", value: draft.from, max: draft.to || void 0, onChange: (e) => setDraft((d) => ({ ...d, from: e.target.value })) })), /* @__PURE__ */ h("div", { className: "xs-filterbar__item" }, /* @__PURE__ */ h("label", { htmlFor: "xs-req-to" }, "结束日期"), /* @__PURE__ */ h(Input, { id: "xs-req-to", type: "date", value: draft.to, min: draft.from || void 0, onChange: (e) => setDraft((d) => ({ ...d, to: e.target.value })) })), /* @__PURE__ */ h("div", { className: "xs-filterbar__item" }, /* @__PURE__ */ h("label", { htmlFor: "xs-req-datefield" }, "日期字段"), /* @__PURE__ */ h(Select, { id: "xs-req-datefield", value: draft.date_field, onChange: (e) => setDraft((d) => ({ ...d, date_field: e.target.value })) }, /* @__PURE__ */ h("option", { value: "updated" }, "最近更新"), /* @__PURE__ */ h("option", { value: "created" }, "创建时间"))), /* @__PURE__ */ h("div", { className: "xs-filterbar__actions" }, /* @__PURE__ */ h(Button, { variant: "primary", icon: "search", onClick: apply2 }, "应用筛选"), /* @__PURE__ */ h(Button, { icon: "refresh", onClick: reset, disabled: !hasFilters && !draft.q && !draft.from && !draft.to && !draft.customer }, "清除筛选"), /* @__PURE__ */ h(Button, { variant: "ghost", icon: advanced ? "chevronUp" : "chevronDown", "aria-expanded": advanced ? "true" : "false", onClick: () => setAdvanced((v) => !v) }, advanced ? "收起高级筛选" : "高级筛选"))), advanced ? /* @__PURE__ */ h("div", { className: "xs-filterbar", role: "group", "aria-label": "高级筛选" }, /* @__PURE__ */ h("div", { className: "xs-filterbar__item" }, /* @__PURE__ */ h("label", { htmlFor: "xs-req-status" }, "状态"), /* @__PURE__ */ h(Select, { id: "xs-req-status", value: draft.status, onChange: (e) => setDraft((d) => ({ ...d, status: e.target.value })) }, STATUS_OPTIONS.map(([v, l]) => /* @__PURE__ */ h("option", { key: v, value: v }, l)))), /* @__PURE__ */ h("div", { className: "xs-filterbar__item" }, /* @__PURE__ */ h("label", { htmlFor: "xs-req-route" }, "路线"), /* @__PURE__ */ h(Select, { id: "xs-req-route", value: draft.route, onChange: (e) => setDraft((d) => ({ ...d, route: e.target.value })) }, ROUTE_OPTIONS.map(([v, l]) => /* @__PURE__ */ h("option", { key: v, value: v }, l)))), /* @__PURE__ */ h("div", { className: "xs-filterbar__item" }, /* @__PURE__ */ h("label", { htmlFor: "xs-req-owner" }, "负责人"), /* @__PURE__ */ h(Select, { id: "xs-req-owner", value: draft.owner, onChange: (e) => setDraft((d) => ({ ...d, owner: e.target.value })) }, /* @__PURE__ */ h("option", { value: "" }, "全部负责人"), ownerOptions.map((u) => /* @__PURE__ */ h("option", { key: u.id, value: u.id }, u.name)), draft.owner && !ownerOptions.some((u) => u.id === draft.owner) ? /* @__PURE__ */ h("option", { value: draft.owner }, draft.owner) : null)), /* @__PURE__ */ h("div", { className: "xs-filterbar__item" }, /* @__PURE__ */ h("label", { htmlFor: "xs-req-sort" }, "排序"), /* @__PURE__ */ h(Select, { id: "xs-req-sort", value: q.sort, onChange: (e) => setQuery({ sort: e.target.value, page: 1 }) }, /* @__PURE__ */ h("option", { value: "-updated_at" }, "最近更新（新→旧）"), /* @__PURE__ */ h("option", { value: "updated_at" }, "最近更新（旧→新）"), /* @__PURE__ */ h("option", { value: "-created_at" }, "最新创建"), /* @__PURE__ */ h("option", { value: "created_at" }, "最早创建"))), /* @__PURE__ */ h("div", { className: "xs-filterbar__actions" }, /* @__PURE__ */ h("span", { className: "xs-small xs-muted" }, "高级条件点击“应用筛选”生效"))) : null, q.status === "active" ? /* @__PURE__ */ h("div", { style: { marginBottom: 12 } }, /* @__PURE__ */ h(Notice, { tone: "info" }, "当前为“进行中需求”分组（不含已交付/已归档/已取消/已合并）；与首页 KPI 口径一致。")) : null, res.error && !res.data ? /* @__PURE__ */ h(ErrorState, { error: res.error, title: "需求列表加载失败", onRetry: res.reload }) : loading ? /* @__PURE__ */ h(Card, null, /* @__PURE__ */ h(LoadingBlock, { label: "正在加载需求列表", rows: 5 })) : !items.length ? hasFilters ? /* @__PURE__ */ h(Card, null, /* @__PURE__ */ h(
    EmptyState2,
    {
      icon: "search",
      title: "没有符合条件的需求",
      description: "当前筛选组合没有匹配需求。已保留您的输入，可调整条件或清除筛选查看全部。",
      action: /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(Button, { variant: "primary", icon: "refresh", onClick: reset }, "清除筛选"), canWrite ? /* @__PURE__ */ h(Button, { icon: "plus", onClick: openNew }, "新增需求") : null)
    }
  )) : /* @__PURE__ */ h(Card, null, /* @__PURE__ */ h(
    EmptyState2,
    {
      icon: "file",
      title: "还没有需求",
      description: "新增需求后，助手会把自然语言与图片/文件整理成结构化画像，并在关键硬约束确认后生成方案。",
      action: canWrite ? /* @__PURE__ */ h(Button, { variant: "primary", icon: "plus", onClick: openNew }, "新增需求") : null
    }
  )) : /* @__PURE__ */ h("div", null, /* @__PURE__ */ h("div", { className: "xs-row xs-row--between", style: { marginBottom: 8 } }, /* @__PURE__ */ h("span", { className: "xs-filter-count" }, "共 ", total, " 条需求", res.data && res.data._clientFiltered ? "（本地分组过滤）" : "", " · 第 ", q.page, " / ", Math.max(1, Math.ceil(total / Number(q.page_size || 20))), " 页"), res.loading ? /* @__PURE__ */ h("span", { className: "xs-row xs-row--tight xs-small xs-muted", role: "status" }, /* @__PURE__ */ h(Skeleton, { width: 56, height: 10 }), " 更新中…") : null), /* @__PURE__ */ h(TableWrap, { label: "需求列表" }, /* @__PURE__ */ h("thead", null, /* @__PURE__ */ h("tr", null, /* @__PURE__ */ h(Th, null, "客户"), sortBtn("title", "需求标题 / 摘要"), /* @__PURE__ */ h(Th, null, "阶段 / 进度"), sortBtn("updated_at", "当前版本"), /* @__PURE__ */ h(Th, null, "路线"), /* @__PURE__ */ h(Th, null, "负责人"), sortBtn("updated_at", "最近更新"), /* @__PURE__ */ h(Th, null, "操作"))), /* @__PURE__ */ h("tbody", null, items.map((r) => {
    const st = statusInfo(REQ_STATUS, r.status, r.status_label);
    const sid = currentSchemeId(r);
    const prog = normProgress2(r.progress);
    const tone = r.status === "failed" ? "danger" : r.status === "needs_evidence" ? "warning" : r.status === "delivered" ? "success" : "info";
    return /* @__PURE__ */ h("tr", { key: r.id }, /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("div", null, r.customer_name || "—"), /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, r.customer_code || r.customer_id || "")), /* @__PURE__ */ h("td", { style: { minWidth: 220 } }, /* @__PURE__ */ h("div", { className: "xs-table__cell--strong" }, /* @__PURE__ */ h("a", { href: `#/requirements/${r.id}` }, r.title || r.code || "未命名需求")), /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, r.code ? /* @__PURE__ */ h("span", { className: "xs-mono" }, r.code, " · ") : null, /* @__PURE__ */ h("span", { className: "xs-clamp-2" }, r.description || r.summary || "—"))), /* @__PURE__ */ h("td", { style: { minWidth: 150 } }, /* @__PURE__ */ h(StatusBadge, { map: REQ_STATUS, status: r.status, fallback: r.status_label || st.label }), /* @__PURE__ */ h("div", { style: { marginTop: 6, maxWidth: 150 } }, /* @__PURE__ */ h(Progress, { value: prog, tone, showValue: false, height: 4 })), /* @__PURE__ */ h("div", { className: "xs-small xs-muted", style: { marginTop: 2 } }, prog, "%")), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("span", { className: "xs-tag" }, r.current_version ? typeof r.current_version === "number" ? `V${r.current_version}` : r.current_version : r.current_baseline_version || "—")), /* @__PURE__ */ h("td", null, r.route_code || r.route ? /* @__PURE__ */ h(Badge, { tone: "info" }, r.route_code || r.route) : /* @__PURE__ */ h("span", { className: "xs-muted" }, "—")), /* @__PURE__ */ h("td", null, r.owner_name || (r.owner_id ? ownerOptions.find((u) => u.id === r.owner_id)?.name || r.owner_id : "—")), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("div", null, fmtRelative(r.updated_at || r.updated)), /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, fmtDateTime(r.updated_at || r.updated))), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("div", { className: "xs-inline-actions" }, /* @__PURE__ */ h("a", { className: "xs-btn xs-btn--secondary xs-btn--compact", href: `#/requirements/${r.id}` }, "查看"), canWrite && ["received", "clarifying", "needs_evidence", "baseline_confirmed", "failed"].includes(r.status) ? /* @__PURE__ */ h(Button, { size: "sm", variant: "ghost", icon: "message", onClick: () => setModal({ requirementId: r.id, key: `resume-${r.id}-${Date.now()}` }) }, "继续澄清") : null, sid ? /* @__PURE__ */ h("a", { className: "xs-btn xs-btn--ghost xs-btn--compact", href: `#/requirements/${r.id}/solutions/${sid}` }, "打开报告") : null)));
  }))), /* @__PURE__ */ h(
    Pagination,
    {
      page: Number(q.page) || 1,
      pageSize: Number(q.page_size) || 20,
      total,
      onChange: (p) => setQuery({ page: p }, { resetPage: false }),
      onPageSize: (s) => setQuery({ page_size: s, page: 1 }),
      label: "需求列表分页"
    }
  )), ctx.demo && !items.length && !res.error ? null : null, /* @__PURE__ */ h(
    NewRequirementModal,
    {
      key: modal ? modal.key : "closed",
      ctx,
      open: !!modal,
      initialCustomerId: modal ? modal.customerId || "" : "",
      initialRequirementId: modal ? modal.requirementId || "" : "",
      onClose: closeModal,
      onSaved: () => {
        res.reload();
      }
    }
  ));
}
function normalizeVersions(data, detail) {
  const out = [];
  const push = (arr, defaultKind) => {
    ;
    (Array.isArray(arr) ? arr : []).forEach((v) => {
      if (!v) return;
      const kind = v.kind || v.type || defaultKind;
      const schemeId = kind === "scheme" ? v.scheme_id || v.id || v.scheme?.id || "" : "";
      const versionNo = v.version_no !== void 0 ? v.version_no : v.version;
      const isBaseline = kind === "baseline" || kind === "g0";
      out.push({
        kind: isBaseline ? "baseline" : "scheme",
        key: `${kind}-${v.id || v.scheme_id || versionNo}-${v.created_at || v.generated_at || ""}`,
        id: v.id || v.scheme_id || v.baseline_id || "",
        schemeId,
        version_no: versionNo,
        label: v.label || v.version_label || v.code || "",
        status: v.status || v.decision || "",
        status_label: v.status_label || v.decision_label || "",
        route_code: v.route_code || v.route || "",
        created_at: v.created_at || v.confirmed_at || v.generated_at || v.at || v.timestamp || "",
        parent: v.parent_version_no || v.parent_scheme_id || v.parent_id || v.supersedes_id || "",
        summary: v.summary || v.diff_summary || v.change_summary || "",
        confirmed: v.confirmed !== void 0 ? v.confirmed : isBaseline
      });
    });
  };
  if (data) {
    if (Array.isArray(data)) push(data, void 0);
    else {
      push(data.baselines || data.baseline_versions || (Array.isArray(data.items) ? data.items.filter((x) => (x.kind || "").includes("baseline")) : []), "baseline");
      push(data.schemes || data.scheme_versions || (Array.isArray(data.items) ? data.items.filter((x) => !(x.kind || "").includes("baseline")) : []), "scheme");
    }
  }
  if (!out.length && detail) {
    push(detail.baselines || detail.baseline_versions || (detail.current_baseline ? [detail.current_baseline] : []), "baseline");
    push(detail.schemes || detail.scheme_versions || [], "scheme");
  }
  out.sort((a, b) => String(b.created_at || "").localeCompare(String(a.created_at || "")));
  return out;
}
function attachmentList(detail) {
  if (!detail) return [];
  const atts = detail.attachments || detail.files || [];
  return Array.isArray(atts) ? atts : [];
}
function memoryId(m) {
  return m.id || m.memory_id;
}
function memoryText(m) {
  return m.content || m.text || m.summary || m.statement || m.value || m.title || "（未命名记忆）";
}
function RequirementDetailPage({ ctx, id }) {
  const res = useResource(() => api.requirement(id), [id, ctx.pageNonce]);
  const versionsRes = useResource(() => api.requirementVersions(id).catch(() => null), [id, ctx.pageNonce, res.data && res.data.updated_at]);
  const [modal, setModal] = (0, import_react8.useState)(null);
  const [memBusy, setMemBusy] = (0, import_react8.useState)("");
  const [memError, setMemError] = (0, import_react8.useState)(null);
  const [memDelete, setMemDelete] = (0, import_react8.useState)(null);
  const canWrite = ctx.can("requirements.write");
  const canConfirmMemory = ctx.can("memory.confirm") || ctx.can("memory.write");
  const canDeleteMemory = ctx.can("memory.write");
  const data = res.data;
  const profile = (0, import_react8.useMemo)(() => parseProfile(data || {}), [data]);
  const memories = (0, import_react8.useMemo)(() => {
    const arr = data && (data.memories || data.memory_candidates) || [];
    return Array.isArray(arr) ? arr : [];
  }, [data]);
  const versions = (0, import_react8.useMemo)(() => normalizeVersions(versionsRes.data, data), [versionsRes.data, data]);
  if (res.loading && !data) {
    return /* @__PURE__ */ h("div", { className: "xs-stack" }, /* @__PURE__ */ h(Skeleton, { width: 200, height: 14 }), /* @__PURE__ */ h(Skeleton, { width: "55%", height: 32 }), /* @__PURE__ */ h(Card, null, /* @__PURE__ */ h(LoadingBlock, { label: "正在加载需求详情", rows: 6 })));
  }
  if (res.error && !data) {
    return /* @__PURE__ */ h("div", { className: "xs-stack" }, /* @__PURE__ */ h(PageHeader, { eyebrow: "需求及方案管理", title: "需求详情", back: { label: "返回需求列表", onClick: () => navigateTo("/requirements") } }), /* @__PURE__ */ h(ErrorState, { error: res.error, title: "需求详情加载失败", onRetry: res.reload }));
  }
  if (!data) return null;
  const st = statusInfo(REQ_STATUS, data.status, data.status_label);
  const prog = normProgress2(data.progress);
  const sid = currentSchemeId(data);
  const baseline = data.current_baseline || data.baseline || (Array.isArray(data.baselines) && data.baselines.length ? data.baselines[data.baselines.length - 1] : null);
  const g0Done = !!(baseline && (baseline.id || baseline.version_no || baseline.confirmed || baseline.status === "confirmed")) || !!data.g0_confirmed || data.status === "baseline_confirmed" || ["matching", "optimizing", "researching", "recommending", "verifying", "awaiting_confirm", "delivered", "feedback_triage"].includes(data.status);
  const schemeList = Array.isArray(data.schemes) ? data.schemes : [];
  const latestScheme = data.current_scheme || data.latest_scheme || (sid ? schemeList.find((s) => s.id === sid) || schemeList[schemeList.length - 1] : schemeList[schemeList.length - 1]);
  const atts = attachmentList(data);
  const messages = data.messages || [];
  const customerHref = data.customer_id || data.customer && data.customer.id ? `#/customers/${data.customer_id || data.customer.id}` : "";
  const customerName = data.customer_name || data.customer && data.customer.name || "";
  const aa = data.allowed_actions || {};
  const canDialogue = aa.can_dialogue !== void 0 ? aa.can_dialogue : canWrite;
  const canGenerate = aa.can_generate_scheme !== void 0 ? aa.can_generate_scheme : canWrite;
  const canConfirmG0 = aa.can_confirm_g0 !== void 0 ? aa.can_confirm_g0 : canWrite;
  const openModal = (opts) => setModal({ requirementId: id, key: `resume-${Date.now()}`, ...opts || {} });
  const closeModal = () => {
    setModal(null);
    res.reload();
  };
  const reopen = (error, kind) => setMemError(errorText(error));
  const actMemory = async (m, action) => {
    const mid = memoryId(m);
    if (!mid) return;
    setMemBusy(`${action}-${mid}`);
    setMemError(null);
    try {
      if (action === "confirm") await api.confirmMemory(mid, { confirmed: true });
      else if (action === "delete") {
        await api.deleteMemory(mid);
      }
      ctx.toast("success", action === "confirm" ? "记忆候选已确认" : "记忆候选已删除");
      res.reload();
    } catch (e) {
      reopen(e);
      ctx.toast("error", `记忆操作失败：${errorText(e)}`, { error: e });
    } finally {
      setMemBusy("");
    }
  };
  return /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(
    PageHeader,
    {
      eyebrow: `需求及方案管理 / 需求 ${data.code || id}`,
      title: data.title || "未命名需求",
      description: /* @__PURE__ */ h("span", { className: "xs-row xs-row--tight" }, /* @__PURE__ */ h(StatusBadge, { map: REQ_STATUS, status: data.status, fallback: data.status_label || st.label }), customerName ? customerHref ? /* @__PURE__ */ h("a", { href: customerHref }, customerName) : /* @__PURE__ */ h("span", null, customerName) : null, data.route_code ? /* @__PURE__ */ h(Badge, { tone: "info" }, data.route_code) : null, /* @__PURE__ */ h("span", null, "最近更新 ", fmtRelative(data.updated_at)), g0Done ? /* @__PURE__ */ h(Badge, { tone: "success", icon: "check" }, "G0 已确认") : /* @__PURE__ */ h(Badge, { tone: "warning" }, "G0 未确认")),
      back: { label: "返回需求列表", onClick: () => navigateTo("/requirements") },
      actions: /* @__PURE__ */ h(Fragment, null, sid ? /* @__PURE__ */ h("a", { className: "xs-btn xs-btn--primary", href: `#/requirements/${id}/solutions/${sid}` }, /* @__PURE__ */ h(Icon, { name: "file", size: 16 }), /* @__PURE__ */ h("span", { className: "xs-btn__label" }, "查看最新方案")) : ctx.can("schemes.generate") && (canGenerate || canConfirmG0) ? /* @__PURE__ */ h(Button, { variant: "primary", icon: "sparkle", onClick: () => openModal() }, g0Done ? "生成方案" : "继续澄清并生成方案") : null, canDialogue ? /* @__PURE__ */ h(Button, { icon: "message", onClick: () => openModal() }, "继续澄清") : null, /* @__PURE__ */ h(Button, { icon: "refresh", onClick: res.reload }, "刷新"))
    }
  ), data.status === "failed" ? /* @__PURE__ */ h("div", { style: { marginBottom: 16 } }, /* @__PURE__ */ h(Notice, { tone: "danger", title: "该需求上次处理失败" }, data.error_message || data.last_error || "处理失败，未生成完整结果。已保存的需求画像与附件保留，可重试继续澄清/生成。", canGenerate || canDialogue ? /* @__PURE__ */ h("div", { style: { marginTop: 8 } }, /* @__PURE__ */ h(Button, { size: "sm", icon: "refresh", onClick: () => openModal() }, "重试")) : null)) : null, String(data.status || "").includes("needs_evidence") ? /* @__PURE__ */ h("div", { style: { marginBottom: 16 } }, /* @__PURE__ */ h(Notice, { tone: "warning", title: "证据不足" }, "当前知识库/产品库证据不足以支持硬约束；可补充知识文档、继续澄清约束，或经授权进行 R3 库外探索。系统不会编造引用或降低硬门槛。")) : null, data.analysis_error || data.parse_error ? /* @__PURE__ */ h("div", { style: { marginBottom: 16 } }, /* @__PURE__ */ h(Notice, { tone: "warning", title: "结构化解析有缺项" }, data.analysis_error || data.parse_error, "。已保留原始文本与可用字段。")) : null, /* @__PURE__ */ h("div", { className: "xs-stat-row" }, /* @__PURE__ */ h("div", { className: "xs-stat" }, /* @__PURE__ */ h("div", { className: "xs-stat__label" }, "当前阶段"), /* @__PURE__ */ h("div", { className: "xs-stat__value", style: { fontSize: 18, lineHeight: "28px" } }, st.label), /* @__PURE__ */ h("div", { style: { marginTop: 6 } }, /* @__PURE__ */ h(Progress, { value: prog, tone: data.status === "failed" ? "danger" : data.status === "delivered" ? "success" : "info", showValue: false, height: 4 })), /* @__PURE__ */ h("div", { className: "xs-stat__meta" }, "进度 ", prog, "%")), /* @__PURE__ */ h("div", { className: "xs-stat" }, /* @__PURE__ */ h("div", { className: "xs-stat__label" }, "当前版本"), /* @__PURE__ */ h("div", { className: "xs-stat__value", style: { fontSize: 18, lineHeight: "28px" } }, latestScheme && (latestScheme.version_no || latestScheme.version_label) ? `方案 V${latestScheme.version_no || String(latestScheme.version_label).replace(/^V/i, "")}` : baseline && baseline.version_no ? `基线 R${baseline.version_no}` : "—"), /* @__PURE__ */ h("div", { className: "xs-stat__meta" }, latestScheme ? /* @__PURE__ */ h(StatusBadge, { map: SCHEME_STATUS, status: latestScheme.status, fallback: latestScheme.status_label }) : g0Done ? "G0 基线已确认" : "仅需求草稿")), /* @__PURE__ */ h("div", { className: "xs-stat" }, /* @__PURE__ */ h("div", { className: "xs-stat__label" }, "负责人"), /* @__PURE__ */ h("div", { className: "xs-stat__value", style: { fontSize: 18, lineHeight: "28px" } }, data.owner_name || "—"), /* @__PURE__ */ h("div", { className: "xs-stat__meta" }, data.created_by_name ? `创建人 ${data.created_by_name}` : data.customer_name ? `客户 ${data.customer_name}` : "")), /* @__PURE__ */ h("div", { className: "xs-stat" }, /* @__PURE__ */ h("div", { className: "xs-stat__label" }, "最近更新"), /* @__PURE__ */ h("div", { className: "xs-stat__value", style: { fontSize: 18, lineHeight: "28px" } }, fmtRelative(data.updated_at)), /* @__PURE__ */ h("div", { className: "xs-stat__meta" }, fmtDateTime(data.updated_at)))), /* @__PURE__ */ h("div", { className: "xs-detail-grid xs-detail-grid--2" }, /* @__PURE__ */ h("div", { className: "xs-stack" }, /* @__PURE__ */ h(
    Card,
    {
      title: "需求画像",
      subtitle: "已确认的硬约束、假设与未知分开呈现；未确认字段不会写成已确认。",
      actions: canWrite ? /* @__PURE__ */ h("div", { className: "xs-row xs-row--tight" }, /* @__PURE__ */ h(Button, { size: "sm", icon: "refresh", onClick: res.reload }, "刷新"), canDialogue || canGenerate || canConfirmG0 ? /* @__PURE__ */ h(Button, { size: "sm", icon: "message", onClick: () => openModal() }, g0Done ? "补充/生成" : "继续澄清") : null) : null
    },
    /* @__PURE__ */ h(ProfilePanel, { profile, detail: data, showGaps: true, maxGaps: 3 })
  ), /* @__PURE__ */ h(Card, { title: `对话与澄清记录（${messages.length}）`, subtitle: "用户消息与助手澄清回复；按时间顺序。" }, !messages.length ? /* @__PURE__ */ h(EmptyState2, { icon: "message", title: "暂无澄清对话", description: "开始分析后，助手的结构化问题与您的答复会记录在这里。", compact: true }) : /* @__PURE__ */ h("div", { className: "xs-chat" }, messages.map((m, i) => {
    const role = m.role || m.sender || m.author_role || "assistant";
    const content = messageText2(m);
    return /* @__PURE__ */ h("div", { key: m.id || i, className: `xs-msg ${role === "user" ? "xs-msg--user" : "xs-msg--assistant"}` }, /* @__PURE__ */ h("div", { className: "xs-msg__meta" }, role === "user" ? "我" : "小塑助手", " · ", fmtDateTime(m.created_at || m.time), m.round ? ` · 第 ${m.round} 轮` : ""), /* @__PURE__ */ h("div", { className: "xs-msg__content" }, typeof content === "string" ? content : JSON.stringify(content)));
  }))), /* @__PURE__ */ h(Card, { title: `附件（${atts.length}）`, subtitle: "图片与文件解析结果用于画像与方案；失败项可回到继续澄清对话框重试。" }, !atts.length ? /* @__PURE__ */ h(EmptyState2, { icon: "paperclip", title: "暂无附件", description: "图片、PDF、DOCX、XLSX、CSV 会在上传后解析，作为需求画像的证据来源。", compact: true }) : /* @__PURE__ */ h("div", { className: "xs-files" }, atts.map((a, i) => {
    const isImg = String(a.mime || "").startsWith("image/");
    const url = a.content_url ? apiUrl(a.content_url) : "";
    return /* @__PURE__ */ h("div", { className: "xs-file", key: a.id || i }, isImg && url ? /* @__PURE__ */ h("img", { className: "xs-file__thumb", src: url, alt: a.original_name || "需求附件图片", loading: "lazy" }) : /* @__PURE__ */ h("span", { className: "xs-file__icon" }, /* @__PURE__ */ h(Icon, { name: "file", size: 16 })), /* @__PURE__ */ h("div", { className: "xs-file__main" }, /* @__PURE__ */ h("div", { className: "xs-file__name", title: a.original_name || a.name }, a.original_name || a.name || "附件"), /* @__PURE__ */ h("div", { className: "xs-file__meta" }, /* @__PURE__ */ h("span", null, a.mime || ""), a.size ? /* @__PURE__ */ h("span", null, Math.max(1, Math.round(Number(a.size) / 1024)), " KB") : null, /* @__PURE__ */ h(Badge, { tone: a.parse_status === "error" ? "danger" : a.parse_status === "parsed_with_warnings" ? "warning" : "success" }, a.parse_status === "error" ? "解析失败" : a.parse_status === "parsed_with_warnings" ? "解析有警告" : "已解析"), a.parse_error ? /* @__PURE__ */ h("span", { style: { color: "var(--xs-color-danger)" } }, a.parse_error) : null), a.extracted_text || a.ocr_text ? /* @__PURE__ */ h("details", { className: "xs-candidate__details" }, /* @__PURE__ */ h("summary", null, "解析文本预览"), /* @__PURE__ */ h("div", { className: "xs-pre", style: { marginTop: 6 } }, String(a.extracted_text || a.ocr_text).slice(0, 1500))) : null), url ? /* @__PURE__ */ h("a", { className: "xs-btn xs-btn--ghost xs-btn--compact", href: url, target: "_blank", rel: "noopener noreferrer" }, "查看原件 ", /* @__PURE__ */ h(Icon, { name: "external", size: 13 })) : null);
  })))), /* @__PURE__ */ h("div", { className: "xs-stack" }, /* @__PURE__ */ h(Card, { title: "基线与版本", subtitle: "G0 基线不可变；每次反馈/重算生成新版本，旧版本保留。" }, baseline && (baseline.id || baseline.version_no || baseline.confirmed) ? /* @__PURE__ */ h("div", { className: "xs-annotation", style: { marginBottom: 12 } }, /* @__PURE__ */ h("div", { className: "xs-annotation__meta" }, /* @__PURE__ */ h(Badge, { tone: "success", icon: "check" }, "G0 基线已确认"), /* @__PURE__ */ h("span", null, "基线 ", baseline.version_no ? `R${baseline.version_no}` : baseline.code || ""), /* @__PURE__ */ h("span", null, fmtDateTime(baseline.confirmed_at || baseline.created_at))), /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, baseline.summary || baseline.summary_text || "G0 基线已写入且不可变；后续反馈可产生新基线版本。")) : /* @__PURE__ */ h(Notice, { tone: "warning", title: "尚未确认 G0 基线", action: canWrite ? /* @__PURE__ */ h(Button, { size: "sm", icon: "sparkle", onClick: () => openModal() }, "继续澄清并确认 G0") : null }, "在确认关键硬约束并解决阻断缺口前，不会生成生产配方或方案版本。"), latestScheme ? /* @__PURE__ */ h("div", { className: "xs-annotation", style: { marginBottom: 12 } }, /* @__PURE__ */ h("div", { className: "xs-annotation__meta" }, /* @__PURE__ */ h(Badge, { tone: "info" }, "当前方案"), /* @__PURE__ */ h("span", null, "V", latestScheme.version_no || latestScheme.version || "?"), /* @__PURE__ */ h(StatusBadge, { map: SCHEME_STATUS, status: latestScheme.status, fallback: latestScheme.status_label }), latestScheme.route_code ? /* @__PURE__ */ h("span", { className: "xs-tag" }, latestScheme.route_code) : null), /* @__PURE__ */ h("div", { className: "xs-row", style: { marginTop: 6 } }, /* @__PURE__ */ h("a", { className: "xs-btn xs-btn--secondary xs-btn--compact", href: `#/requirements/${id}/solutions/${latestScheme.id || sid}` }, "查看方案详情"), /* @__PURE__ */ h("a", { className: "xs-btn xs-btn--ghost xs-btn--compact", href: `#/requirements/${id}/solutions/${latestScheme.id || sid}` }, "打开报告 ", /* @__PURE__ */ h(Icon, { name: "arrowRight", size: 13 })))) : null, versions.length ? /* @__PURE__ */ h("ol", { className: "xs-timeline", "aria-label": "版本时间线" }, versions.map((v) => /* @__PURE__ */ h("li", { key: v.key, className: `xs-timeline__item ${v.kind === "scheme" && v.id && v.id === sid ? "xs-timeline__item--active" : ""}` }, /* @__PURE__ */ h("div", { className: "xs-timeline__head" }, /* @__PURE__ */ h("div", { className: "xs-timeline__title" }, v.kind === "baseline" ? /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h("span", { className: "xs-tag xs-tag--info" }, "基线"), " ", v.version_no !== void 0 && v.version_no !== null ? `R${v.version_no}` : v.label || "G0", /* @__PURE__ */ h(Badge, { tone: v.status === "confirmed" || v.confirmed ? "success" : "neutral" }, v.status === "confirmed" || v.confirmed ? "已确认" : v.status_label || v.status || "基线")) : /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h("span", { className: "xs-tag xs-tag--accent" }, "方案"), " ", v.version_no !== void 0 && v.version_no !== null ? `V${v.version_no}` : v.label || "方案", /* @__PURE__ */ h(StatusBadge, { map: SCHEME_STATUS, status: v.status, fallback: v.status_label }), v.route_code ? /* @__PURE__ */ h("span", { className: "xs-tag" }, v.route_code) : null)), /* @__PURE__ */ h("span", { className: "xs-timeline__time" }, fmtDateTime(v.created_at))), v.summary ? /* @__PURE__ */ h("div", { className: "xs-timeline__body" }, v.summary) : null, /* @__PURE__ */ h("div", { className: "xs-timeline__meta" }, v.parent ? /* @__PURE__ */ h("span", null, "父版本 ", String(v.parent)) : null, v.kind === "scheme" && (v.schemeId || v.id) ? /* @__PURE__ */ h("a", { href: `#/requirements/${id}/solutions/${v.schemeId || v.id}` }, "打开该版本 ", /* @__PURE__ */ h(Icon, { name: "arrowRight", size: 12 })) : null)))) : /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "暂无版本记录；确认 G0 后会出现基线版本，生成方案后会出现方案版本。")), /* @__PURE__ */ h(Card, { title: "记忆候选", subtitle: "从本次需求与反馈提取的可复用信息；确认/删除仅作用于本人或授权范围。" }, memError ? /* @__PURE__ */ h("div", { style: { marginBottom: 8 } }, /* @__PURE__ */ h(Notice, { tone: "danger" }, memError)) : null, !memories.length ? /* @__PURE__ */ h(EmptyState2, { icon: "sparkle", title: "暂无记忆候选", description: "需求澄清或反馈完成后，助手会把可复用的偏好/约束列为候选，需人工确认后才会用于后续需求。", compact: true }) : /* @__PURE__ */ h("div", { className: "xs-col xs-col--tight" }, memories.map((m) => {
    const mid = memoryId(m);
    const confirmed = !!(m.confirmed || m.status === "confirmed" || m.status === "active");
    return /* @__PURE__ */ h("div", { className: "xs-annotation", key: mid || Math.random() }, /* @__PURE__ */ h("div", { className: "xs-annotation__meta" }, /* @__PURE__ */ h(Badge, { tone: confirmed ? "success" : "warning" }, confirmed ? "已确认" : m.status_label || m.status || "待确认"), m.scope ? /* @__PURE__ */ h("span", { className: "xs-tag" }, typeof m.scope === "string" ? m.scope : JSON.stringify(m.scope)) : null, m.kind || m.memory_type ? /* @__PURE__ */ h("span", { className: "xs-tag" }, m.kind || m.memory_type) : null, /* @__PURE__ */ h("span", null, fmtRelative(m.created_at || m.updated_at))), /* @__PURE__ */ h("div", { className: "xs-small", style: { overflowWrap: "anywhere" } }, memoryText(m)), canConfirmMemory ? /* @__PURE__ */ h("div", { className: "xs-row", style: { marginTop: 6 } }, !confirmed ? /* @__PURE__ */ h(Button, { size: "sm", icon: "check", loading: memBusy === `confirm-${mid}`, onClick: () => actMemory(m, "confirm") }, "确认可用于后续") : null, canDeleteMemory ? /* @__PURE__ */ h(Button, { size: "sm", variant: "ghost", icon: "trash", loading: memBusy === `delete-${mid}`, onClick: () => setMemDelete(m) }, "删除") : null) : null);
  }))), data.description ? /* @__PURE__ */ h(Card, { title: "原始需求描述" }, /* @__PURE__ */ h("p", { style: { whiteSpace: "pre-wrap", overflowWrap: "anywhere" } }, data.description), /* @__PURE__ */ h("div", { className: "xs-small xs-muted", style: { marginTop: 8 } }, "创建于 ", fmtDateTime(data.created_at), data.source ? ` · 来源 ${data.source}` : "", data.version_no ? ` · 需求记录 v${data.version_no}` : "")) : null)), /* @__PURE__ */ h(
    NewRequirementModal,
    {
      key: modal ? modal.key : "closed-detail",
      ctx,
      open: !!modal,
      initialRequirementId: modal ? modal.requirementId || id : "",
      initialCustomerId: data.customer_id || "",
      startInOutput: !!(modal && modal.startInOutput),
      onClose: closeModal,
      onSaved: () => {
        res.reload();
      }
    }
  ), /* @__PURE__ */ h(
    ConfirmDialog,
    {
      open: !!memDelete,
      title: "删除记忆候选",
      message: "确认删除这条记忆候选？删除后将不再用于后续需求澄清；已封存报告中的引用不受影响。",
      confirmLabel: "确认删除",
      tone: "danger",
      icon: "trash",
      loading: !!memDelete && memBusy === `delete-${memoryId(memDelete)}`,
      onClose: () => setMemDelete(null),
      onConfirm: () => {
        const m = memDelete;
        setMemDelete(null);
        actMemory(m, "delete");
      }
    }
  ));
}

// plugins/xiaosu-workbench/client/src/pages/SchemeDetailPage.jsx
var import_react9 = require("react");
var ROUTE_LABELS = { R1: "R1 现有产品推荐", R2: "R2 同基体优化", R3: "R3 库外探索" };
var COV = {
  met: { label: "满足", tone: "success" },
  not_met: { label: "未满足", tone: "danger" },
  not_comparable: { label: "不可比", tone: "warning" },
  unknown: { label: "未知", tone: "neutral" },
  assumed: { label: "假设（不计作满足）", tone: "warning" },
  not_applicable: { label: "不适用", tone: "neutral" }
};
var CONF = {
  high: { label: "高", tone: "success", pct: 88 },
  medium: { label: "中", tone: "warning", pct: 62 },
  low: { label: "低", tone: "danger", pct: 32 }
};
function confInfo(v) {
  if (v === null || v === void 0 || v === "") return { label: "—", tone: "neutral", pct: null };
  if (typeof v === "number") {
    const pct = v <= 1 ? Math.round(v * 100) : Math.round(v);
    return { label: `${pct}%`, tone: pct >= 75 ? "success" : pct >= 50 ? "warning" : "danger", pct };
  }
  const k = String(v).toLowerCase();
  return CONF[k] || { label: String(v), tone: "neutral", pct: null };
}
function matchInfo(v) {
  const n = Number(v);
  if (v === null || v === void 0 || v === "" || isNaN(n)) return { label: "—", pct: null, tone: "" };
  const pct = n <= 1 && n > 0 ? Math.round(n * 100) : Math.round(n);
  return { label: String(pct), pct, tone: pct >= 75 ? "" : pct >= 50 ? "warning" : "danger" };
}
function objText(v) {
  if (v === null || v === void 0 || v === "") return "";
  if (typeof v === "string" || typeof v === "number" || typeof v === "boolean") return String(v);
  if (Array.isArray(v)) return v.map(objText).filter(Boolean).join("；");
  const keys = ["text", "label", "name", "title", "description", "note", "summary", "reason", "statement", "value", "effect", "risk", "action", "item", "content"];
  for (let i = 0; i < keys.length; i += 1) {
    const val = v[keys[i]];
    if (val !== void 0 && val !== null && val !== "" && typeof val !== "object") return `${keys[i] === "text" || keys[i] === "label" || keys[i] === "title" || keys[i] === "name" ? "" : ""}${String(val)}`;
  }
  const parts = Object.keys(v).filter((k) => v[k] !== null && v[k] !== void 0 && v[k] !== "" && typeof v[k] !== "object").map((k) => `${k}: ${v[k]}`);
  return parts.length ? parts.join("；") : JSON.stringify(v);
}
function listText(arr) {
  if (!Array.isArray(arr)) return arr ? [objText(arr)] : [];
  return arr.map((x) => objText(x)).filter(Boolean);
}
function gapText(g) {
  if (!g) return "";
  if (typeof g === "string") return g;
  return `${g.dimension || g.property_code || g.kind || "缺口"}：${g.reason || g.gap || g.message || objText(g)}`;
}
function changeText(ch) {
  if (!ch) return "";
  if (typeof ch === "string") return ch;
  const dim = ch.dimension || ch.property || ch.property_code || ch.component || ch.component_name || ch.aspect || ch.label || ch.name || "变更";
  const from = ch.from !== void 0 ? ch.from : ch.before;
  const to = ch.to !== void 0 ? ch.to : ch.after;
  const bits = [];
  if (from !== void 0 || to !== void 0) bits.push(`${from !== void 0 ? objText(from) : "—"} → ${to !== void 0 ? objText(to) : "—"}`);
  const reason = ch.reason || ch.note || ch.description || ch.rationale || ch.mechanism;
  if (reason) bits.push(objText(reason));
  return `${dim}${bits.length ? `：${bits.join("；")}` : ""}`;
}
function costBasisText(basis) {
  if (!basis) return "";
  if (typeof basis === "string") return basis;
  const parts = [];
  const map = {
    tax_included: "含税",
    includes_tax: "含税",
    includes_mold_amortization: "含模具摊销",
    includes_mold: "含模具摊销",
    scope: "口径",
    note: "说明",
    notes: "说明",
    assumptions: "假设"
  };
  Object.keys(basis).forEach((k) => {
    const v = basis[k];
    if (v === null || v === void 0 || v === "" || Array.isArray(v) ? Array.isArray(v) && !v.length : false) return;
    const label = map[k] || k;
    if (typeof v === "boolean") parts.push(`${label}：${v ? "是" : "否"}`);
    else parts.push(`${label}：${objText(v)}`);
  });
  return parts.join(" · ");
}
var FB_CONSTRAINT_SCHEMA = {
  notched_izod: {
    label: "缺口冲击强度",
    kind: "numeric",
    unit: "kJ/m²",
    operators: [">=", "<=", "range"],
    conditions: [{ key: "temperature_c", label: "测试温度 (℃)", type: "number", required: true, def: "23" }]
  },
  elongation_at_break: {
    label: "断裂标称应变",
    kind: "numeric",
    unit: "%",
    operators: [">=", "<=", "range"],
    conditions: [{ key: "temperature_c", label: "测试温度 (℃)", type: "number", required: true, def: "23" }]
  },
  tensile_strength: {
    label: "拉伸强度",
    kind: "numeric",
    unit: "MPa",
    operators: [">=", "<=", "range"],
    conditions: [{ key: "temperature_c", label: "测试温度 (℃)", type: "number", required: true, def: "23" }]
  },
  hdt: {
    label: "热变形温度",
    kind: "numeric",
    unit: "°C",
    operators: [">=", "<=", "range"],
    conditions: [{ key: "load_mpa", label: "载荷 (MPa)", type: "number", required: true, def: "1.8" }]
  },
  heat_aging_retention: {
    label: "热老化后性能保持率",
    kind: "numeric",
    unit: "%",
    operators: [">=", "<="],
    conditions: [
      { key: "temperature_c", label: "老化温度 (℃)", type: "number", required: true },
      { key: "duration_h", label: "时长 (h)", type: "number", required: true },
      { key: "medium", label: "介质", type: "text", required: true, def: "热空气" }
    ]
  },
  ul94: {
    label: "UL 94 阻燃等级",
    kind: "rating",
    unit: "等级",
    operators: ["eq"],
    ratings: ["HB", "V-2", "V-1", "V-0", "5VB", "5VA"],
    conditions: [{ key: "thickness_mm", label: "试样厚度 (mm)", type: "number", required: true }]
  },
  cost: {
    label: "单件成本",
    kind: "numeric",
    unit: "CNY/piece",
    operators: ["<=", "range"],
    conditions: [{ key: "tax_included", label: "含税（true/false）", type: "boolean", required: false, def: "true" }]
  },
  density: { label: "密度", kind: "numeric", unit: "g/cm³", operators: ["<=", ">=", "range"], conditions: [] },
  water_absorption: {
    label: "吸水率",
    kind: "numeric",
    unit: "%",
    operators: ["<=", "range"],
    conditions: [
      { key: "temperature_c", label: "测试温度 (℃)", type: "number", required: true, def: "23" },
      { key: "duration_h", label: "时长 (h)", type: "number", required: true, def: "24" }
    ]
  },
  compliance: { label: "法规/合规清单", kind: "set", unit: "标准清单", operators: ["contains_all"], conditions: [], setHint: "多个标准用逗号分隔（如 RoHS, REACH, 无卤）" },
  process: { label: "适用工艺", kind: "set", unit: "工艺枚举", operators: ["contains"], conditions: [], setHint: "多个工艺用逗号分隔（如 注塑）" },
  color: { label: "颜色/外观", kind: "text", unit: "", operators: ["eq"], conditions: [] }
};
var PROPERTY_KEYS = Object.keys(FB_CONSTRAINT_SCHEMA);
function newConstraintRow(property = "notched_izod") {
  const schema = FB_CONSTRAINT_SCHEMA[property] || FB_CONSTRAINT_SCHEMA.notched_izod;
  const conditions = {};
  (schema.conditions || []).forEach((c) => {
    if (c.def !== void 0) conditions[c.key] = String(c.def);
  });
  return { property_code: property, operator: schema.operators[0], value: "", value2: "", conditions, priority: "hard" };
}
function buildConstraintPayload(rows) {
  const errors = [];
  const list = [];
  (rows || []).forEach((row, idx) => {
    const schema = FB_CONSTRAINT_SCHEMA[row.property_code];
    if (!schema) {
      errors.push(`第 ${idx + 1} 条约束：未知的物性属性`);
      return;
    }
    const prefix = `第 ${idx + 1} 条约束（${schema.label}）`;
    if (!schema.operators.includes(row.operator)) {
      errors.push(`${prefix}：比较运算符不受支持`);
      return;
    }
    const rawVal = String(row.value === void 0 || row.value === null ? "" : row.value).trim();
    let value;
    if (schema.kind === "numeric") {
      if (!rawVal) {
        errors.push(`${prefix}：请填写目标值`);
        return;
      }
      if (row.operator === "range") {
        const raw2 = String(row.value2 === void 0 || row.value2 === null ? "" : row.value2).trim();
        const a = Number(rawVal);
        const b = Number(raw2);
        if (!raw2 || isNaN(a) || isNaN(b)) {
          errors.push(`${prefix}：range 需要填写最小与最大两个数值`);
          return;
        }
        if (a > b) {
          errors.push(`${prefix}：最小值不能大于最大值`);
          return;
        }
        value = [a, b];
      } else {
        const n = Number(rawVal);
        if (isNaN(n)) {
          errors.push(`${prefix}：目标值必须为数值`);
          return;
        }
        if (n < 0) {
          errors.push(`${prefix}：目标值不能为负`);
          return;
        }
        value = n;
      }
    } else if (schema.kind === "rating") {
      if (!rawVal || !schema.ratings.includes(rawVal)) {
        errors.push(`${prefix}：请选择受控等级（${schema.ratings.join(" / ")}）`);
        return;
      }
      value = rawVal;
    } else if (schema.kind === "set") {
      const items = rawVal.split(/[,，、;；\s]+/).map((x) => x.trim()).filter(Boolean);
      if (!items.length) {
        errors.push(`${prefix}：请填写至少一个值`);
        return;
      }
      value = items;
    } else {
      if (!rawVal) {
        errors.push(`${prefix}：请填写目标值`);
        return;
      }
      value = rawVal;
    }
    const condition = {};
    let condOk = true;
    (schema.conditions || []).forEach((c) => {
      const raw = row.conditions && row.conditions[c.key] !== void 0 ? String(row.conditions[c.key]).trim() : "";
      if (!raw) {
        if (c.required) {
          errors.push(`${prefix}：缺少必需测试条件「${c.label}」`);
          condOk = false;
        }
        return;
      }
      if (c.type === "number") {
        const n = Number(raw);
        if (isNaN(n)) {
          errors.push(`${prefix}：条件「${c.label}」必须为数值`);
          condOk = false;
          return;
        }
        condition[c.key] = n;
      } else if (c.type === "boolean") {
        condition[c.key] = /^(true|1|yes|是)$/i.test(raw);
      } else {
        condition[c.key] = raw;
      }
    });
    if (!condOk) return;
    list.push({
      property_code: row.property_code,
      operator: row.operator,
      value,
      unit: schema.unit || "",
      condition,
      priority: row.priority || "hard",
      is_gate: row.property_code === "compliance" || row.property_code === "process",
      status: "confirmed"
    });
  });
  return { list, errors };
}
function ConstraintRowEditor({ row, index, disabled, onChange, onRemove, canRemove }) {
  const schema = FB_CONSTRAINT_SCHEMA[row.property_code] || FB_CONSTRAINT_SCHEMA.notched_izod;
  const setCond = (key, val) => onChange({ ...row, conditions: { ...row.conditions || {}, [key]: val } });
  const changeProperty = (code) => {
    const next = newConstraintRow(code);
    onChange({ ...next, priority: row.priority || "hard" });
  };
  return /* @__PURE__ */ h("div", { className: "xs-settings-card", style: { padding: "var(--xs-spacing-12)" } }, /* @__PURE__ */ h("div", { className: "xs-row xs-row--between", style: { marginBottom: 8 } }, /* @__PURE__ */ h("span", { className: "xs-strong xs-small" }, "约束 ", index + 1), /* @__PURE__ */ h(Button, { size: "sm", variant: "ghost", icon: "trash", disabled: disabled || !canRemove, onClick: onRemove }, "移除")), /* @__PURE__ */ h("div", { className: "xs-form-grid" }, /* @__PURE__ */ h(Field, { label: "物性属性", htmlFor: `xs-fbc-prop-${index}`, className: "xs-field--full" }, /* @__PURE__ */ h(Select, { id: `xs-fbc-prop-${index}`, value: row.property_code, disabled, onChange: (e) => changeProperty(e.target.value) }, PROPERTY_KEYS.map((k) => /* @__PURE__ */ h("option", { key: k, value: k }, FB_CONSTRAINT_SCHEMA[k].label, "（", k, "）")))), /* @__PURE__ */ h(Field, { label: "比较运算符", htmlFor: `xs-fbc-op-${index}` }, /* @__PURE__ */ h(Select, { id: `xs-fbc-op-${index}`, value: row.operator, disabled, onChange: (e) => onChange({ ...row, operator: e.target.value, value2: "" }) }, schema.operators.map((op) => /* @__PURE__ */ h("option", { key: op, value: op }, op, op === "range" ? "（区间）" : "")))), /* @__PURE__ */ h(Field, { label: "优先级", htmlFor: `xs-fbc-pri-${index}`, hint: "hard 为硬约束（参与淘汰）；target/preference 为软目标" }, /* @__PURE__ */ h(Select, { id: `xs-fbc-pri-${index}`, value: row.priority, disabled, onChange: (e) => onChange({ ...row, priority: e.target.value }) }, /* @__PURE__ */ h("option", { value: "hard" }, "hard · 硬约束"), /* @__PURE__ */ h("option", { value: "target" }, "target · 目标"), /* @__PURE__ */ h("option", { value: "preference" }, "preference · 偏好"))), schema.kind === "rating" ? /* @__PURE__ */ h(Field, { label: "目标等级", htmlFor: `xs-fbc-val-${index}`, required: true }, /* @__PURE__ */ h(Select, { id: `xs-fbc-val-${index}`, value: row.value || "", disabled, onChange: (e) => onChange({ ...row, value: e.target.value }) }, /* @__PURE__ */ h("option", { value: "" }, "请选择受控等级…"), schema.ratings.map((r) => /* @__PURE__ */ h("option", { key: r, value: r }, r)))) : schema.kind === "set" ? /* @__PURE__ */ h(Field, { label: "目标值（多个用逗号分隔）", htmlFor: `xs-fbc-val-${index}`, required: true, hint: schema.setHint }, /* @__PURE__ */ h(Input, { id: `xs-fbc-val-${index}`, value: row.value || "", disabled, onChange: (e) => onChange({ ...row, value: e.target.value }), placeholder: schema.setHint })) : /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(Field, { label: `目标值${schema.unit ? `（${schema.unit}）` : ""}`, htmlFor: `xs-fbc-val-${index}`, required: true }, /* @__PURE__ */ h(Input, { id: `xs-fbc-val-${index}`, type: schema.kind === "numeric" ? "number" : "text", step: "any", value: row.value || "", disabled, onChange: (e) => onChange({ ...row, value: e.target.value }), placeholder: schema.kind === "numeric" ? "例如 8" : "例如 白色" })), row.operator === "range" ? /* @__PURE__ */ h(Field, { label: `最大目标值${schema.unit ? `（${schema.unit}）` : ""}`, htmlFor: `xs-fbc-val2-${index}`, required: true }, /* @__PURE__ */ h(Input, { id: `xs-fbc-val2-${index}`, type: schema.kind === "numeric" ? "number" : "text", step: "any", value: row.value2 || "", disabled, onChange: (e) => onChange({ ...row, value2: e.target.value }) })) : null), (schema.conditions || []).map((c) => /* @__PURE__ */ h(Field, { key: c.key, label: `${c.label}${c.required ? "" : "（可选）"}`, htmlFor: `xs-fbc-cond-${index}-${c.key}`, required: c.required }, /* @__PURE__ */ h(
    Input,
    {
      id: `xs-fbc-cond-${index}-${c.key}`,
      type: c.type === "number" ? "number" : "text",
      step: "any",
      value: row.conditions && row.conditions[c.key] || "",
      disabled,
      onChange: (e) => setCond(c.key, e.target.value),
      placeholder: c.type === "boolean" ? "true / false" : c.label
    }
  )))), schema.kind === "numeric" || schema.kind === "rating" ? /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "单位：", schema.unit || "—", "；条件必须与结果一起给出（如阻燃必须带试样厚度，热老化必须带温度/时长/介质）。") : null);
}
function EvidenceRows({ evidence, onEvidence }) {
  const list = Array.isArray(evidence) ? evidence : [];
  if (!list.length) return /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "该候选暂无证据引用；无引用的定量主张不作为已证实结论。");
  return /* @__PURE__ */ h("div", { className: "xs-evidence-list" }, list.map((e, i) => /* @__PURE__ */ h("button", { type: "button", className: "xs-evidence", key: e.id || i, onClick: () => onEvidence && onEvidence(e), "aria-label": `查看证据 ${e.asset ? e.asset.title : e.claim || i + 1}` }, /* @__PURE__ */ h("span", { className: "xs-tag" }, e.evidence_level || "—"), /* @__PURE__ */ h("span", { className: "xs-evidence__body" }, /* @__PURE__ */ h("span", { className: "xs-evidence__title" }, e.asset ? e.asset.title : e.claim || "证据引用"), /* @__PURE__ */ h("span", { className: "xs-evidence__meta" }, e.locator ? `定位 ${e.locator}` : "", e.asset && e.asset.version_no ? ` · 资产 v${e.asset.version_no}` : "", e.asset_version ? ` · 引用版本 ${e.asset_version}` : "", e.confidence !== void 0 && e.confidence !== null ? ` · 置信 ${e.confidence}` : "", " · ", "点击查看快照 ", /* @__PURE__ */ h(Icon, { name: "chevronRight", size: 12 })), e.quote ? /* @__PURE__ */ h("span", { className: "xs-evidence__quote" }, String(e.quote).slice(0, 180), String(e.quote).length > 180 ? "…" : "") : null))));
}
function CandidateCard({ c, index, onEvidence, defaultOpen = false }) {
  const route = c.route_code || c.route || "";
  const m = matchInfo(c.match_score);
  const conf = confInfo(c.confidence);
  const gaps = c.key_gaps || [];
  const cost = c.cost || {};
  const costRange = fmtCost(
    cost.min !== void 0 ? cost.min : c.cost_min,
    cost.max !== void 0 ? cost.max : c.cost_max,
    cost.currency || c.cost_currency || "CNY"
  );
  const basis = costBasisText(cost.basis);
  const formula = c.formula || null;
  const comps = formula && (formula.components || []) || [];
  const pw = c.process_window && c.process_window.rows || [];
  const product = c.product || null;
  const coverage = c.coverage_matrix || [];
  const changes = c.changes || [];
  const expected = listText(c.expected_effects);
  const risks = listText(c.risks);
  const validation = listText(c.validation_plan);
  const unchanged = listText(c.unchanged_constraints);
  const evCount = (c.evidence || []).length;
  let totalPct = formula && formula.total_pct !== void 0 && formula.total_pct !== null ? Number(formula.total_pct) : null;
  if (totalPct === null && comps.length) {
    const sum = comps.reduce((acc, x) => acc + (Number(x.mass_pct) || 0), 0);
    totalPct = sum;
  }
  const totalOk = totalPct === null ? null : Math.abs(totalPct - 100) <= 0.1001;
  const validationNote = c.validation_status === "existing_product" ? "现有产品直推（不生成新配方）" : c.validation_status === "exploratory" ? "探索性线索（需试验验证，不可直接量产）" : c.validation_status === "draft_pending_trial" ? "配方草案（需试模/试验验证）" : "";
  return /* @__PURE__ */ h("article", { className: cx("xs-candidate", c.is_primary || index === 0 ? "xs-candidate--selected" : ""), "aria-label": `候选 ${c.rank_no || index + 1}：${c.title || "未命名候选"}` }, /* @__PURE__ */ h("div", { className: "xs-candidate__head" }, /* @__PURE__ */ h("div", { className: "xs-grow" }, /* @__PURE__ */ h("div", { className: "xs-candidate__rank" }, /* @__PURE__ */ h(Badge, { tone: c.is_primary || index === 0 ? "accent" : "neutral" }, "#", c.rank_no || index + 1, c.is_primary || index === 0 ? " 推荐" : " 备选"), route ? /* @__PURE__ */ h(Badge, { tone: "info" }, ROUTE_LABELS[route] || route) : null, validationNote ? /* @__PURE__ */ h(Badge, { tone: "neutral" }, validationNote) : null, c.formula_status === "draft" ? /* @__PURE__ */ h(Badge, { tone: "warning" }, "配方草稿") : null, c.product && c.product.grade_code ? /* @__PURE__ */ h("span", { className: "xs-tag xs-mono" }, c.product.grade_code) : null), /* @__PURE__ */ h("h3", { className: "xs-candidate__title" }, c.title || c.summary || "未命名候选"), c.summary ? /* @__PURE__ */ h("p", { className: "xs-candidate__sub" }, c.summary) : null), /* @__PURE__ */ h("div", { style: { textAlign: "right", flex: "0 0 auto" } }, /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "匹配度（加权覆盖率）"), /* @__PURE__ */ h("div", { style: { display: "flex", alignItems: "baseline", gap: 4, justifyContent: "flex-end" } }, /* @__PURE__ */ h("span", { className: "xs-mono", style: { fontSize: 24, fontWeight: 700, lineHeight: "32px" } }, m.label), m.pct !== null ? /* @__PURE__ */ h("span", { className: "xs-small xs-muted" }, "/ 100") : null), m.pct !== null ? /* @__PURE__ */ h("div", { className: `xs-match-bar ${m.tone ? `xs-match-bar--${m.tone}` : ""}`, "aria-hidden": "true" }, /* @__PURE__ */ h("span", { style: { width: `${Math.max(0, Math.min(100, m.pct))}%` } })) : null)), /* @__PURE__ */ h("div", { className: "xs-candidate__scores" }, /* @__PURE__ */ h("div", { className: "xs-score" }, /* @__PURE__ */ h("div", { className: "xs-score__label" }, "匹配度（非成功率）"), /* @__PURE__ */ h("div", { className: "xs-score__value" }, m.label, m.pct !== null ? /* @__PURE__ */ h("span", { className: "xs-small xs-muted" }, " /100") : null), /* @__PURE__ */ h("div", { className: "xs-score__bar", "aria-hidden": "true" }, /* @__PURE__ */ h("span", { style: { width: `${Math.max(0, Math.min(100, m.pct || 0))}%` } }))), /* @__PURE__ */ h("div", { className: `xs-score ${conf.tone === "warning" ? "xs-score--warning" : conf.tone === "danger" ? "xs-score--danger" : ""}` }, /* @__PURE__ */ h("div", { className: "xs-score__label" }, "可信度（证据强度）"), /* @__PURE__ */ h("div", { className: "xs-score__value" }, conf.label), conf.pct !== null ? /* @__PURE__ */ h("div", { className: "xs-score__bar", "aria-hidden": "true" }, /* @__PURE__ */ h("span", { style: { width: `${conf.pct}%` } })) : null), /* @__PURE__ */ h("div", { className: `xs-score ${(c.gap_count || 0) > 0 ? "xs-score--warning" : ""}` }, /* @__PURE__ */ h("div", { className: "xs-score__label" }, "关键缺口 / 证据"), /* @__PURE__ */ h("div", { className: "xs-score__value" }, c.gap_count !== void 0 && c.gap_count !== null ? c.gap_count : gaps.length, " ", /* @__PURE__ */ h("span", { className: "xs-small xs-muted" }, "项缺口 · ", evCount, " 条证据")))), /* @__PURE__ */ h("div", { className: "xs-candidate__facts" }, /* @__PURE__ */ h("span", null, /* @__PURE__ */ h(Icon, { name: "chart", size: 13 }), " 成本区间（非报价）：", /* @__PURE__ */ h("strong", { className: "xs-mono" }, costRange)), basis ? /* @__PURE__ */ h("span", { className: "xs-small xs-muted" }, "口径：", basis) : null), gaps.length ? /* @__PURE__ */ h("div", { className: "xs-candidate__tags", "aria-label": "关键缺口" }, gaps.slice(0, 6).map((g, i) => /* @__PURE__ */ h("span", { className: `xs-tag ${g.severity === "high" ? "xs-tag--danger" : g.severity === "medium" ? "xs-tag--warning" : ""}`, key: i, title: gapText(g) }, /* @__PURE__ */ h(Icon, { name: "alert", size: 11 }), " ", String(gpShort(g)).slice(0, 48), String(gpShort(g)).length > 48 ? "…" : "")), gaps.length > 6 ? /* @__PURE__ */ h("span", { className: "xs-small xs-muted" }, "等 ", gaps.length, " 项") : null) : /* @__PURE__ */ h("div", { className: "xs-candidate__tags" }, /* @__PURE__ */ h(Badge, { tone: "success", icon: "check" }, "未列出关键缺口")), c.reasoning_summary ? /* @__PURE__ */ h("div", { className: "xs-small xs-muted", style: { whiteSpace: "pre-wrap", overflowWrap: "anywhere" } }, c.reasoning_summary) : null, /* @__PURE__ */ h("details", { className: "xs-candidate__details", open: defaultOpen }, /* @__PURE__ */ h("summary", null, "展开详细评估：覆盖矩阵、变更与机制、配方/工艺、证据"), /* @__PURE__ */ h("div", { className: "xs-subsection" }, /* @__PURE__ */ h("div", { className: "xs-subsection__title" }, "约束覆盖矩阵（", coverage.length, "）"), coverage.length ? /* @__PURE__ */ h("div", { className: "xs-matrix-wrap" }, /* @__PURE__ */ h("table", { className: "xs-table" }, /* @__PURE__ */ h("thead", null, /* @__PURE__ */ h("tr", null, /* @__PURE__ */ h("th", { scope: "col" }, "约束"), /* @__PURE__ */ h("th", { scope: "col" }, "要求"), /* @__PURE__ */ h("th", { scope: "col" }, "候选值"), /* @__PURE__ */ h("th", { scope: "col" }, "状态"), /* @__PURE__ */ h("th", { scope: "col" }, "说明"))), /* @__PURE__ */ h("tbody", null, coverage.map((r, i) => {
    const st = COV[r.status] || { label: r.status || "—", tone: "neutral" };
    return /* @__PURE__ */ h("tr", { key: r.constraint_id || i }, /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("div", { className: "xs-strong" }, r.dimension || r.label || r.property_code || "约束"), /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, r.priority === "hard" ? "硬约束" : r.priority === "target" ? "目标" : r.priority === "preference" ? "偏好" : r.priority || "", r.is_gate ? " · 门槛" : "", r.test_standard ? ` · ${r.test_standard}` : "")), /* @__PURE__ */ h("td", null, r.target_display || valueLabel(r.value)), /* @__PURE__ */ h("td", null, r.product_value !== null && r.product_value !== void 0 && r.product_value !== "" ? `${valueLabel(r.product_value)} ${r.product_unit || ""}` : "—", r.projected ? /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "预测值") : null), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h(Badge, { tone: st.tone }, st.label)), /* @__PURE__ */ h("td", { style: { minWidth: 160 } }, /* @__PURE__ */ h("div", { className: "xs-small" }, r.gap || r.reason || r.note || "—"), r.condition_diff ? /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "条件差异：", r.condition_diff) : null));
  })))) : /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "暂无覆盖矩阵数据；请以证据与验证计划为准。")), changes.length ? /* @__PURE__ */ h("div", { className: "xs-subsection" }, /* @__PURE__ */ h("div", { className: "xs-subsection__title" }, "变更与机制"), /* @__PURE__ */ h("ul", { className: "xs-profile__list" }, changes.map((ch, i) => /* @__PURE__ */ h("li", { key: i }, /* @__PURE__ */ h(Icon, { name: "arrowRight", size: 13 }), /* @__PURE__ */ h("span", null, changeText(ch)))))) : null, c.mechanism && (typeof c.mechanism === "string" || Object.keys(c.mechanism || {}).length) ? /* @__PURE__ */ h("div", { className: "xs-subsection" }, /* @__PURE__ */ h("div", { className: "xs-subsection__title" }, "机理说明"), /* @__PURE__ */ h("p", { className: "xs-small", style: { overflowWrap: "anywhere", whiteSpace: "pre-wrap" } }, typeof c.mechanism === "string" ? c.mechanism : listText([c.mechanism]).join("；") || objText(c.mechanism))) : null, unchanged.length ? /* @__PURE__ */ h("div", { className: "xs-subsection" }, /* @__PURE__ */ h("div", { className: "xs-subsection__title" }, "保持不变的约束/基体"), /* @__PURE__ */ h("ul", { className: "xs-profile__list" }, unchanged.map((x, i) => /* @__PURE__ */ h("li", { key: i }, /* @__PURE__ */ h(Icon, { name: "check", size: 13 }), /* @__PURE__ */ h("span", null, x)))), route === "R2" ? /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "R2 候选保持基体聚合物不变；同功能助剂替换记录在变更中。") : null) : null, expected.length ? /* @__PURE__ */ h("div", { className: "xs-subsection" }, /* @__PURE__ */ h("div", { className: "xs-subsection__title" }, "预期效果"), /* @__PURE__ */ h("ul", { className: "xs-profile__list" }, expected.map((x, i) => /* @__PURE__ */ h("li", { key: i }, /* @__PURE__ */ h(Icon, { name: "arrowRight", size: 13 }), /* @__PURE__ */ h("span", null, x))))) : null, risks.length ? /* @__PURE__ */ h("div", { className: "xs-subsection" }, /* @__PURE__ */ h("div", { className: "xs-subsection__title" }, "风险"), /* @__PURE__ */ h("ul", { className: "xs-profile__list" }, risks.map((x, i) => /* @__PURE__ */ h("li", { key: i }, /* @__PURE__ */ h(Icon, { name: "alert", size: 13 }), /* @__PURE__ */ h("span", null, x))))) : null, validation.length ? /* @__PURE__ */ h("div", { className: "xs-subsection" }, /* @__PURE__ */ h("div", { className: "xs-subsection__title" }, "验证计划"), /* @__PURE__ */ h("ol", { className: "xs-help-list", style: { listStyle: "decimal", paddingLeft: 18 } }, validation.map((x, i) => /* @__PURE__ */ h("li", { key: i }, x)))) : null, /* @__PURE__ */ h("div", { className: "xs-subsection" }, /* @__PURE__ */ h("div", { className: "xs-subsection__title" }, /* @__PURE__ */ h(Icon, { name: "layers", size: 14 }), " 配方骨架（质量分数）", formula ? /* @__PURE__ */ h("span", { className: "xs-tag xs-mono" }, formula.formula_code || "配方", formula.version_no ? ` · v${formula.version_no}` : "") : null, formula && formula.status ? /* @__PURE__ */ h("span", { className: "xs-tag" }, formula.status) : null, totalPct !== null ? /* @__PURE__ */ h(Badge, { tone: totalOk ? "success" : "danger" }, "合计 ", Number(totalPct).toFixed(3), "%") : null), comps.length ? /* @__PURE__ */ h("div", { className: "xs-matrix-wrap" }, /* @__PURE__ */ h("table", { className: "xs-table" }, /* @__PURE__ */ h("thead", null, /* @__PURE__ */ h("tr", null, /* @__PURE__ */ h("th", { scope: "col" }, "组分"), /* @__PURE__ */ h("th", { scope: "col" }, "角色"), /* @__PURE__ */ h("th", { scope: "col", className: "xs-table__num" }, "质量分数 %"), /* @__PURE__ */ h("th", { scope: "col" }, "证据"), /* @__PURE__ */ h("th", { scope: "col", className: "xs-table__num" }, "单位成本"))), /* @__PURE__ */ h("tbody", null, comps.map((comp, i) => {
    const masked = comp.mass_pct === null || comp.mass_pct === void 0;
    return /* @__PURE__ */ h("tr", { key: comp.id || i }, /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("div", { className: "xs-strong" }, comp.component_name || comp.component_code || "组分"), /* @__PURE__ */ h("div", { className: "xs-small xs-muted xs-mono" }, comp.component_code || "", comp.add_stage ? ` · ${comp.add_stage}` : "")), /* @__PURE__ */ h("td", null, comp.role || "—"), /* @__PURE__ */ h("td", { className: "xs-table__num" }, masked ? /* @__PURE__ */ h("span", { className: "xs-mask" }, "•••") : `${valueLabel(comp.mass_pct)}`), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("span", { className: "xs-small" }, comp.evidence_asset_id ? `资产 ${comp.evidence_asset_id}` : comp.source || "—")), /* @__PURE__ */ h("td", { className: "xs-table__num" }, comp.unit_cost_per_kg !== null && comp.unit_cost_per_kg !== void 0 ? `${valueLabel(comp.unit_cost_per_kg)} ${comp.price_currency || ""}` : "—"));
  })))) : /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, route === "R1" ? "R1 现有产品直推：不改配方、不生成新配比。" : "尚未返回配方组分；R3 不生成精确配比，R2 草案需工程复核。"), comps.some((x) => x.mass_pct === null || x.mass_pct === void 0) ? /* @__PURE__ */ h("div", { className: "xs-small xs-muted", style: { marginTop: 4 } }, "“•••”表示当前账号无该组分比例的字段级访问权限或数据被掩码；掩码值不参与合计判断，请以服务端口径为准。") : null, formula && totalPct !== null && !totalOk ? /* @__PURE__ */ h("div", { style: { marginTop: 6 } }, /* @__PURE__ */ h(Notice, { tone: "danger" }, "质量分数合计为 ", Number(totalPct).toFixed(3), "%，偏离 100%（容差 ±0.1 个百分点）；该配方不可直接用于生产，需复核。")) : null, formula && formula.purpose ? /* @__PURE__ */ h("div", { className: "xs-small xs-muted", style: { marginTop: 4 } }, "用途：", formula.purpose) : null), /* @__PURE__ */ h("div", { className: "xs-subsection" }, /* @__PURE__ */ h("div", { className: "xs-subsection__title" }, /* @__PURE__ */ h(Icon, { name: "clock", size: 14 }), " 工艺窗口", c.process_window && c.process_window.window_group_id ? /* @__PURE__ */ h("span", { className: "xs-tag xs-mono" }, c.process_window.window_group_id) : null, c.process_window && c.process_window.status ? /* @__PURE__ */ h("span", { className: "xs-tag" }, c.process_window.status) : null), pw.length ? /* @__PURE__ */ h("div", { className: "xs-matrix-wrap" }, /* @__PURE__ */ h("table", { className: "xs-table" }, /* @__PURE__ */ h("thead", null, /* @__PURE__ */ h("tr", null, /* @__PURE__ */ h("th", { scope: "col" }, "阶段"), /* @__PURE__ */ h("th", { scope: "col" }, "参数"), /* @__PURE__ */ h("th", { scope: "col", className: "xs-table__num" }, "最小"), /* @__PURE__ */ h("th", { scope: "col", className: "xs-table__num" }, "典型"), /* @__PURE__ */ h("th", { scope: "col", className: "xs-table__num" }, "最大"), /* @__PURE__ */ h("th", { scope: "col" }, "单位"), /* @__PURE__ */ h("th", { scope: "col" }, "条件 / 风险"))), /* @__PURE__ */ h("tbody", null, pw.map((r, i) => /* @__PURE__ */ h("tr", { key: r.id || i }, /* @__PURE__ */ h("td", null, r.stage || "—"), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("div", { className: "xs-strong" }, r.param_name || r.param_code || "参数"), /* @__PURE__ */ h("div", { className: "xs-small xs-muted xs-mono" }, r.param_code || "")), /* @__PURE__ */ h("td", { className: "xs-table__num" }, r.min_val !== null && r.min_val !== void 0 ? valueLabel(r.min_val) : "—"), /* @__PURE__ */ h("td", { className: "xs-table__num" }, r.typ_val !== null && r.typ_val !== void 0 ? valueLabel(r.typ_val) : "—"), /* @__PURE__ */ h("td", { className: "xs-table__num" }, r.max_val !== null && r.max_val !== void 0 ? valueLabel(r.max_val) : "—"), /* @__PURE__ */ h("td", null, r.unit || "—"), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("div", { className: "xs-small" }, r.risk_notes || r.condition && typeof r.condition === "object" ? objText(r.condition) : r.condition || "—"))))))) : /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, route === "R1" ? "R1 现有产品直推：不改工艺；按产品 TDS 推荐工艺执行。" : "尚未返回工艺窗口；需工艺工程师确认后使用。")), product ? /* @__PURE__ */ h("div", { className: "xs-subsection" }, /* @__PURE__ */ h("div", { className: "xs-subsection__title" }, /* @__PURE__ */ h(Icon, { name: "database", size: 14 }), " 现有产品信息"), /* @__PURE__ */ h(
    DetailList,
    {
      columns: 3,
      items: [
        { label: "牌号", value: product.grade_code },
        { label: "名称", value: product.name },
        { label: "供应商", value: product.supplier },
        { label: "类别", value: product.material_category || product.polymer_code },
        { label: "颜色", value: product.color },
        { label: "状态 / 版本", value: `${product.status || "—"}${product.version_no ? ` · v${product.version_no}` : ""}` },
        { label: "应用", value: valueLabel(product.application_tags) },
        { label: "工艺", value: valueLabel(product.process_methods) },
        { label: "合规", value: valueLabel(product.compliance) },
        { label: "成本区间", value: fmtCost(product.cost_min, product.cost_max, product.cost_currency), wide: true }
      ]
    }
  )) : null, /* @__PURE__ */ h("div", { className: "xs-subsection" }, /* @__PURE__ */ h("div", { className: "xs-subsection__title" }, /* @__PURE__ */ h(Icon, { name: "link", size: 14 }), " 证据与引用（", evCount, "）"), /* @__PURE__ */ h(EvidenceRows, { evidence: c.evidence, onEvidence })), c.score_basis || (c.confidence_reasons || []).length ? /* @__PURE__ */ h("div", { className: "xs-subsection" }, /* @__PURE__ */ h("div", { className: "xs-subsection__title" }, "评分口径与可信度依据"), c.score_basis ? /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "评分口径：", c.score_basis) : null, (c.confidence_reasons || []).length ? /* @__PURE__ */ h("ul", { className: "xs-profile__list", style: { marginTop: 4 } }, c.confidence_reasons.map((x, i) => /* @__PURE__ */ h("li", { key: i }, /* @__PURE__ */ h(Icon, { name: "info", size: 13 }), /* @__PURE__ */ h("span", null, objText(x))))) : null) : null));
}
function gpShort(g) {
  if (!g) return "";
  if (typeof g === "string") return g;
  return `${g.dimension || g.property_code || g.kind || "缺口"}：${g.reason || g.gap || g.message || ""}`;
}
function EvidenceDrawer({ evidence, onClose }) {
  const e = evidence || {};
  const asset = e.asset || {};
  const viewUrl = e.view_url ? apiUrl(e.view_url) : "";
  const srcUrl = e.url && /^https?:\/\//i.test(String(e.url)) ? String(e.url) : "";
  return /* @__PURE__ */ h(
    Drawer,
    {
      open: !!evidence,
      title: asset.title || e.claim || "证据引用",
      subtitle: `${asset.asset_type_label || asset.asset_type || "证据"} · 证据等级 ${e.evidence_level || "—"}`,
      size: "md",
      icon: "link",
      onClose,
      footer: /* @__PURE__ */ h(Fragment, null, viewUrl ? /* @__PURE__ */ h(Button, { variant: "primary", icon: "external", onClick: () => window.open(viewUrl, "_blank", "noopener,noreferrer") }, "打开证据页") : null, srcUrl ? /* @__PURE__ */ h(Button, { icon: "link", onClick: () => window.open(srcUrl, "_blank", "noopener,noreferrer") }, "打开来源链接") : null, /* @__PURE__ */ h(Button, { onClick: onClose }, "关闭"))
    },
    !evidence ? null : /* @__PURE__ */ h("div", { className: "xs-stack xs-stack--sm" }, /* @__PURE__ */ h(Notice, { tone: "info", title: "引用快照说明" }, "证据引用固定在方案版本上（引用版本与快照哈希不随知识资产新版本变化）。若外部来源不可达，仍展示本地快照片段并标注“需复核”；证据不可达不代表其为真。"), /* @__PURE__ */ h("div", null, /* @__PURE__ */ h("div", { className: "xs-subsection__title" }, "关键主张"), /* @__PURE__ */ h("p", { style: { overflowWrap: "anywhere" } }, e.claim || "—")), /* @__PURE__ */ h("div", null, /* @__PURE__ */ h("div", { className: "xs-subsection__title" }, "原文快照片段"), /* @__PURE__ */ h("div", { className: "xs-evidence__quote", style: { fontSize: 14, lineHeight: "22px", paddingLeft: 12 } }, e.quote || "（无快照片段；请打开证据页查看）")), /* @__PURE__ */ h(
      DetailList,
      {
        columns: 2,
        items: [
          { label: "证据等级", value: e.evidence_level ? `${e.evidence_level} · ${EVIDENCE_LEVELS[e.evidence_level] || ""}` : "—" },
          { label: "置信度", value: valueLabel(e.confidence) },
          { label: "知识资产", value: asset.title || asset.asset_key || "—" },
          { label: "资产类型", value: asset.asset_type_label || asset.asset_type || "—" },
          { label: "引用资产版本", value: e.asset_version !== void 0 && e.asset_version !== null ? String(e.asset_version) : asset.version_no ? String(asset.version_no) : "—" },
          { label: "当前资产状态", value: asset.status || "—" },
          { label: "定位（locator）", value: e.locator || "—" },
          { label: "许可", value: asset.license || "—" },
          { label: "抓取时间", value: fmtDateTime(e.captured_at) },
          { label: "快照哈希", value: e.quote_hash || "—" },
          { label: "来源 URL", value: srcUrl || e.url || "—", wide: true }
        ]
      }
    ), e.url && !srcUrl ? /* @__PURE__ */ h(Notice, { tone: "warning", title: "来源链接不可点击" }, "来源地址未通过协议白名单或不可达；已展示本地快照片段，请人工复核。不会生成可点击的非白名单链接。") : null, !viewUrl ? /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "该引用未返回受控证据页地址；可回到知识库查看对应资产（如可见）。") : null)
  );
}
function GateModal({ gate, decision, scheme, onClose, onDone }) {
  const [comment, setComment] = (0, import_react9.useState)("");
  const [selected, setSelected] = (0, import_react9.useState)([]);
  const [busy, setBusy] = (0, import_react9.useState)(false);
  const [error, setError] = (0, import_react9.useState)(null);
  const isReject = decision === "rejected";
  const isG1Approve = gate === "G1" && decision === "approved";
  const candidates = scheme && scheme.candidates || [];
  (0, import_react9.useEffect)(() => {
    if (gate) {
      setComment("");
      setSelected(isG1Approve ? candidates.filter((c) => c.is_primary).map((c) => c.id) : []);
      setError(null);
    }
  }, [gate, decision]);
  const submit = async () => {
    if (!gate || busy) return;
    if (isReject && !comment.trim()) {
      setError({ _local: true, message: `退回时必须填写${gate === "G1" ? "退回原因/评审意见" : "复核意见"}` });
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const body = { decision, comment: comment.trim() };
      if (gate === "G1" && decision === "approved") body.selected_candidates = selected;
      const res = gate === "G1" ? await api.g1(scheme.id, body) : await api.g2(scheme.id, body);
      onDone(res || {});
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };
  return /* @__PURE__ */ h(
    Modal,
    {
      open: !!gate,
      title: gate === "G1" ? `G1 方向确认 · ${isReject ? "退回" : "通过"}` : `G2 工程复核 · ${isReject ? "退回" : "通过并封存"}`,
      subtitle: gate === "G1" ? "G1 确认推荐方向与候选范围（材料/工艺工程师或管理员）。" : "G2 工程复核通过后将封存方案并生成封存版报告（工艺/质量或管理员）；封存正文不可改。",
      size: "wide",
      icon: "shield",
      onClose,
      footer: /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(Button, { onClick: onClose, disabled: busy }, "取消"), /* @__PURE__ */ h(Button, { variant: isReject ? "danger" : "primary", loading: busy, onClick: submit, icon: isReject ? "xCircle" : "check" }, gate === "G1" ? isReject ? "确认退回" : "通过 G1" : isReject ? "确认退回" : "通过 G2 并封存"))
    },
    /* @__PURE__ */ h("div", { className: "xs-stack xs-stack--sm" }, isG1Approve && candidates.length ? /* @__PURE__ */ h("div", null, /* @__PURE__ */ h("div", { className: "xs-subsection__title" }, "限定通过范围（可选）"), /* @__PURE__ */ h("div", { className: "xs-col xs-col--tight" }, candidates.map((c) => {
      const checked = selected.includes(c.id);
      return /* @__PURE__ */ h("label", { className: "xs-check", key: c.id }, /* @__PURE__ */ h(
        "input",
        {
          type: "checkbox",
          checked,
          onChange: (e) => setSelected((prev) => e.target.checked ? [...prev, c.id] : prev.filter((x) => x !== c.id))
        }
      ), /* @__PURE__ */ h("span", { className: "xs-check__label" }, "#", c.rank_no || "?", " ", c.title || "候选", /* @__PURE__ */ h("span", { className: "xs-check__hint" }, ROUTE_LABELS[c.route_code] || c.route_code || "", " · 匹配度 ", matchInfo(c.match_score).label)));
    })), /* @__PURE__ */ h("div", { className: "xs-small xs-muted", style: { marginTop: 4 } }, "不勾选表示批准全部候选方向；勾选后仅通过的候选纳入后续 G2 范围。")) : null, /* @__PURE__ */ h(
      Field,
      {
        label: isReject ? gate === "G1" ? "退回原因 / 评审意见" : "退回原因 / 复核意见" : "评审意见（可选）",
        htmlFor: "xs-gate-comment",
        required: isReject,
        error: error && error._local ? error.message : "",
        hint: isReject ? "退回原因必填；将写入审批记录、需求阻塞说明与审计，旧版本保留。" : gate === "G1" ? "通过后方案进入待 G2 工程复核；不会自动封存。" : "通过后立即封存并生成封存版报告，旧草案保留。"
      },
      /* @__PURE__ */ h(Textarea, { id: "xs-gate-comment", rows: 4, value: comment, onChange: (e) => {
        setComment(e.target.value);
        setError(null);
      }, placeholder: isReject ? "请说明需要调整/补充的内容与验证要求…" : "可填写关注点、限制条件与后续验证要求…", autoFocus: true, "data-autofocus": "true" })
    ), error && !error._local ? /* @__PURE__ */ h(Notice, { tone: "danger", title: "操作失败" }, errorText(error), errorMeta(error) ? /* @__PURE__ */ h("div", { className: "xs-small xs-mono" }, errorMeta(error)) : null) : null, /* @__PURE__ */ h(Notice, { tone: "info" }, gate === "G1" ? "G1/G2 均由服务端状态机校验；无对应角色权限时按钮不可用，不能由 Agent 或前端代替批准。" : "G2 通过要求 G1 已批准且基线一致；不满足时服务端会拒绝并说明原因，旧版本不受影响。"))
  );
}
function SchemeDetailPage({ ctx, requirementId, schemeKey }) {
  const reqRes = useResource(() => api.requirement(requirementId), [requirementId, ctx.pageNonce]);
  const resolvedId = (0, import_react9.useMemo)(() => {
    const schemes = reqRes.data && reqRes.data.schemes || [];
    const k = String(schemeKey || "");
    const direct = schemes.find((s) => s.id === k);
    if (direct) return direct.id;
    const norm = k.replace(/^[vV]/, "").toLowerCase();
    const byVer = schemes.find((s) => String(s.version_no) === norm || String(s.version_label || "").toLowerCase() === k.toLowerCase());
    if (byVer) return byVer.id;
    if (reqRes.loading && !reqRes.data) return "";
    return k;
  }, [reqRes.data, reqRes.loading, schemeKey]);
  const schemeRes = useResource(() => resolvedId ? api.scheme(resolvedId) : Promise.resolve(null), [resolvedId, ctx.pageNonce]);
  const data = schemeRes.data && schemeRes.data.scheme ? schemeRes.data.scheme : schemeRes.data;
  const [tab, setTab] = (0, import_react9.useState)(() => ["overview", "evidence", "versions", "report", "feedback"].includes(ctx.route.query.tab) ? ctx.route.query.tab : "overview");
  const [evidence, setEvidence] = (0, import_react9.useState)(null);
  const [gate, setGate] = (0, import_react9.useState)(null);
  const [repStamp, setRepStamp] = (0, import_react9.useState)(() => Date.now());
  const [annotText, setAnnotText] = (0, import_react9.useState)("");
  const [annotAnchor, setAnnotAnchor] = (0, import_react9.useState)("");
  const [annotBusy, setAnnotBusy] = (0, import_react9.useState)(false);
  const [annotError, setAnnotError] = (0, import_react9.useState)(null);
  const annotRef = (0, import_react9.useRef)(null);
  const [fb, setFb] = (0, import_react9.useState)({ rating: 0, category: "", comment: "", candidate_id: "", trial_result: "", new_requirement: "", confirm_update: false, constraints: [newConstraintRow()] });
  const [fbBusy, setFbBusy] = (0, import_react9.useState)(false);
  const [fbError, setFbError] = (0, import_react9.useState)(null);
  const [fbResult, setFbResult] = (0, import_react9.useState)(null);
  const reloadAll = (0, import_react9.useCallback)(() => {
    schemeRes.reload();
    reqRes.reload();
  }, [schemeRes, reqRes]);
  (0, import_react9.useEffect)(() => {
    if (ctx.route.query.tab && ["overview", "evidence", "versions", "report", "feedback"].includes(ctx.route.query.tab)) setTab(ctx.route.query.tab);
  }, []);
  if (reqRes.error && !reqRes.data && !schemeRes.data && !schemeRes.loading) {
    return /* @__PURE__ */ h("div", { className: "xs-stack" }, /* @__PURE__ */ h(PageHeader, { eyebrow: "需求及方案", title: "方案详情", back: { label: "返回需求", onClick: () => navigateBack(ctx, requirementId) } }), /* @__PURE__ */ h(ErrorState, { error: reqRes.error, title: "需求与方案加载失败", onRetry: () => {
      reqRes.reload();
      schemeRes.reload();
    } }));
  }
  if ((schemeRes.loading || reqRes.loading && !resolvedId) && !data) {
    return /* @__PURE__ */ h("div", { className: "xs-stack" }, /* @__PURE__ */ h(Skeleton, { width: 200, height: 14 }), /* @__PURE__ */ h(Skeleton, { width: "55%", height: 32 }), /* @__PURE__ */ h(Card, null, /* @__PURE__ */ h(LoadingBlock, { label: "正在加载方案详情", rows: 6 })));
  }
  if (schemeRes.error && !data) {
    return /* @__PURE__ */ h("div", { className: "xs-stack" }, /* @__PURE__ */ h(PageHeader, { eyebrow: "需求及方案管理 / 方案详情", title: `方案 ${schemeKey}`, back: { label: "返回需求", onClick: () => navigateBack(ctx, requirementId) } }), /* @__PURE__ */ h(ErrorState, { error: schemeRes.error, title: "方案详情加载失败", onRetry: () => {
      schemeRes.reload();
      reqRes.reload();
    } }), /* @__PURE__ */ h(Notice, { tone: "info" }, "如果链接中的版本号无法解析，请返回需求详情选择最新方案。", reqRes.data && (reqRes.data.schemes || []).length ? `该需求共有 ${reqRes.data.schemes.length} 个方案版本。` : ""));
  }
  if (!data) return null;
  const req = data.requirement || reqRes.data || {};
  const candidates = data.candidates || [];
  const aa = data.allowed_actions || {};
  const report = data.report || {};
  const status = data.status;
  const baseline = data.baseline || {};
  const g1 = data.g1 || {};
  const g2 = data.g2 || {};
  const annotations = data.annotations || [];
  const versions = data.versions || [];
  const feedbackList = data.feedback || [];
  const currentLabel = data.version_label || (data.version_no ? `V${data.version_no}` : "");
  const customerName = req.customer_name || req.customer && req.customer.name || "";
  const reportAvailable = !!report.available && !!(report.inline_url || report.html_url);
  const reportSrc = reportAvailable ? `${apiUrl(report.inline_url || report.html_url)}${(report.inline_url || report.html_url).includes("?") ? "&" : "?"}_ts=${repStamp}` : "";
  const canG1 = !!aa.can_g1;
  const canG2 = !!aa.can_g2;
  const canFeedback = aa.can_feedback !== void 0 ? !!aa.can_feedback : ctx.can("requirements.feedback");
  const canAnnotate = aa.can_annotate !== void 0 ? !!aa.can_annotate : ctx.can("schemes.read");
  const canOpen = aa.can_open_external !== void 0 ? !!aa.can_open_external : reportAvailable;
  const openReport = (kind) => {
    let url = "";
    if (kind === "annotated" || kind === "annotatedDownload") url = report.annotated_url || "";
    else if (kind === "download") url = report.download_url || report.inline_url || "";
    else url = report.inline_url || report.html_url || "";
    if (!url) {
      ctx.toast("warning", kind === "annotated" ? "批注版报告尚未生成；请先添加批注后重试" : "报告地址尚未生成；请先重试加载方案");
      return;
    }
    let target = apiUrl(url);
    if (kind === "annotatedDownload") target += `${target.includes("?") ? "&" : "?"}download=1`;
    try {
      window.open(target, "_blank", "noopener,noreferrer");
    } catch (e) {
      ctx.toast("error", "浏览器阻止了新窗口，请允许弹出窗口后重试");
    }
  };
  const submitAnnotation = async () => {
    if (annotBusy) return;
    if (!annotText.trim()) {
      setAnnotError({ _local: true, message: "批注内容不能为空" });
      return;
    }
    setAnnotBusy(true);
    setAnnotError(null);
    try {
      await api.annotation(data.id, { comment: annotText.trim(), anchor: annotAnchor.trim() || null });
      setAnnotText("");
      setAnnotAnchor("");
      ctx.toast("success", "批注已添加（派生数据，不修改封存正文）");
      schemeRes.reload();
    } catch (e) {
      setAnnotError(e);
    } finally {
      setAnnotBusy(false);
    }
  };
  const submitFeedback = async (override) => {
    if (fbBusy) return;
    const errs = [];
    const confirmUpdate = override && override.confirmUpdate !== void 0 ? !!override.confirmUpdate : !!fb.confirm_update;
    const built = buildConstraintPayload(fb.constraints);
    if (!fb.comment.trim()) errs.push("请填写反馈说明");
    if (!fb.category) errs.push("请选择反馈分类");
    if (fb.category === "REQUIREMENT_CHANGE") {
      if (!fb.new_requirement.trim()) errs.push("需求变更请填写新要求/约束说明");
      if (built.errors.length) errs.push(built.errors.slice(0, 3).join("；"));
      if (confirmUpdate && !built.list.length) errs.push("勾选“确认按新要求更新基线并重算”时，必须至少填写一条有效的结构化约束（含必填测试条件）");
    }
    if (errs.length) {
      setFbError({ _local: true, message: errs.join("；") });
      return;
    }
    setFbBusy(true);
    setFbError(null);
    try {
      const commentForApi = (fb.comment.trim() + (fb.category === "REQUIREMENT_CHANGE" && fb.new_requirement.trim() ? `
新要求/约束说明：${fb.new_requirement.trim()}` : "")).slice(0, 4e3);
      const body = {
        rating: fb.rating || null,
        category: fb.category || null,
        comment: commentForApi,
        selected_candidate_id: fb.candidate_id || null,
        trial_result: fb.trial_result.trim() || null
      };
      if (fb.category === "REQUIREMENT_CHANGE") {
        body.new_constraints = built.list;
        body.confirm_baseline_change = confirmUpdate;
      }
      const res = await api.feedback(data.id, body, genKey("feedback"));
      setFbResult(res || {});
      if (confirmUpdate) setFb((f) => ({ ...f, confirm_update: true }));
      const rr = res || {};
      if (rr.new_scheme_id) ctx.toast("success", `反馈已提交并生成新方案版本（旧版本保留只读）`);
      else if (rr.next_action === "confirm_baseline_change") ctx.toast("warning", "已分诊为需求变更，待确认；勾选“确认按新要求更新基线并重算”后重新提交才会生成新基线/新版本");
      else if (rr.failure) ctx.toast("warning", `反馈已记录，但自动重算未完成：${rr.failure.message || rr.failure.code || "请查看分诊结果"}`);
      else ctx.toast("success", "反馈已提交，已按分诊规则处理");
      schemeRes.reload();
      reqRes.reload();
    } catch (e) {
      setFbError(e);
      ctx.toast("error", `提交反馈失败：${errorText(e)}`, { error: e });
    } finally {
      setFbBusy(false);
    }
  };
  const onGateDone = (res) => {
    const g = gate && gate.gate;
    const d = gate && gate.decision;
    setGate(null);
    if (g === "G1") ctx.toast(d === "approved" ? "G1 方向确认已通过，方案进入待 G2 工程复核" : "G1 已退回；旧版本保留，可根据意见调整后重新生成", d === "approved" ? "success" : "warning");
    else ctx.toast(d === "approved" ? "G2 已通过，方案已封存并生成封存版报告" : "G2 已退回；方案状态已回退，旧版本保留", d === "approved" ? "success" : "warning");
    reloadAll();
  };
  const tri = fbResult || {};
  const triage = tri.triage || tri.result || tri;
  const triClass = triage.classification || triage.feedback && triage.feedback.classification || "";
  const triClassLabel = triage.classification_label || FEEDBACK_LABELS[triClass] || triClass;
  const triRoute = triage.route_to || triage.feedback && triage.feedback.route_to || "";
  const triSummary = triage.triage_summary || triage.summary || triage.feedback && triage.feedback.triage_summary || "";
  const triNext = triage.next_action || triage.feedback && triage.feedback.next_action || "";
  const triImpact = triage.impact || triage.feedback && triage.feedback.impact || null;
  const triNewScheme = triage.new_scheme_id || triage.feedback && triage.feedback.new_scheme_id || "";
  const triNewBaseline = triage.new_baseline_id || triage.feedback && triage.feedback.new_baseline_id || "";
  const triFailure = triage.failure || triImpact && triImpact.failure || null;
  const triFollow = triage.follow_up || triImpact && triImpact.follow_up || [];
  const triResultStatus = triage.requirement_status_label || triage.requirement_status || "";
  const triCanConfirm = triNext === "confirm_baseline_change" && fb.category === "REQUIREMENT_CHANGE";
  const TRI_IMPACT_KEYS = [
    "affected_constraints",
    "affected_candidates",
    "affected_evidence",
    "affected_cost",
    "existing_trials",
    "baseline_change",
    "requires_confirmation",
    "old_scheme_status",
    "authorize_external_required",
    "no_go"
  ];
  const TRI_IMPACT_LABELS = {
    affected_constraints: "受影响约束",
    affected_candidates: "受影响候选",
    affected_evidence: "受影响证据 ID",
    affected_cost: "影响成本口径",
    existing_trials: "既有试验回写数",
    baseline_change: "是否变更基线",
    requires_confirmation: "需要用户确认",
    old_scheme_status: "旧方案状态",
    authorize_external_required: "需授权库外探索（R3）",
    no_go: "证据不足，不建议推进"
  };
  const tabs = [
    { id: "overview", label: "方案概览", icon: "layers", count: candidates.length },
    { id: "evidence", label: "证据与引用", icon: "link", count: candidates.reduce((n, c) => n + (c.evidence || []).length, 0) },
    { id: "versions", label: "版本差异", icon: "flow", count: versions.length },
    { id: "report", label: "HTML 报告", icon: "file" },
    { id: "feedback", label: "反馈", icon: "message", count: feedbackList.length }
  ];
  const selectedFeedbackCandidate = candidates.find((c) => c.id === fb.candidate_id);
  return /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(
    PageHeader,
    {
      eyebrow: `需求及方案管理 / 方案 ${currentLabel || data.id}`,
      title: req.title || "方案详情",
      description: /* @__PURE__ */ h("span", { className: "xs-row xs-row--tight" }, /* @__PURE__ */ h(StatusBadge, { map: SCHEME_STATUS, status, fallback: data.status_label }), /* @__PURE__ */ h("span", null, currentLabel), customerName ? /* @__PURE__ */ h("span", null, "· 客户 ", customerName) : null, baseline.version_label || baseline.version_no ? /* @__PURE__ */ h("span", null, "· 基线 ", baseline.version_label || `R${baseline.version_no}`) : null, data.route_code ? /* @__PURE__ */ h("span", null, "· ", ROUTE_LABELS[data.route_code] || data.route_code) : null, data.confidence !== void 0 && data.confidence !== null ? /* @__PURE__ */ h("span", null, "· 可信度 ", confInfo(data.confidence).label) : null, data.created_at ? /* @__PURE__ */ h("span", null, "· 生成于 ", fmtDateTime(data.created_at)) : null),
      back: { label: "返回需求详情", onClick: () => navigateBack(ctx, requirementId) },
      actions: /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(Button, { variant: "primary", icon: "external", onClick: () => openReport("open"), disabled: !reportAvailable || !canOpen }, "打开 HTML 报告"), /* @__PURE__ */ h(Button, { icon: "download", onClick: () => openReport("download"), disabled: !reportAvailable || !canOpen }, "下载"), /* @__PURE__ */ h(
        Button,
        {
          icon: "message",
          onClick: () => {
            setTab("feedback");
            window.setTimeout(() => {
              const el = document.getElementById("xs-fb-comment");
              if (el && el.focus) el.focus();
            }, 80);
          }
        },
        "反馈"
      ), /* @__PURE__ */ h(
        Button,
        {
          icon: "edit",
          onClick: () => {
            setTab("overview");
            window.setTimeout(() => {
              if (annotRef.current && annotRef.current.scrollIntoView) annotRef.current.scrollIntoView({ block: "center" });
              const el = document.getElementById("xs-annot-input");
              if (el && el.focus) el.focus();
            }, 80);
          }
        },
        "添加批注"
      ), /* @__PURE__ */ h(Button, { icon: "refresh", onClick: reloadAll }, "刷新"))
    }
  ), !reportAvailable ? /* @__PURE__ */ h("div", { style: { marginBottom: 16 } }, /* @__PURE__ */ h(
    Notice,
    {
      tone: "warning",
      title: "HTML 报告尚未就绪",
      action: /* @__PURE__ */ h(Button, { size: "sm", icon: "refresh", onClick: () => {
        schemeRes.reload();
        setRepStamp(Date.now());
      } }, "重试加载")
    },
    data.status === "sealed" ? "方案已封存，但服务端尚未返回报告预览地址；请重试加载方案，或稍后从本页重新打开。" : "报告可能仍在生成（或生成失败）。方案内容与候选评估已可查看；报告就绪后可在此预览、打开与下载。",
    report.generated_at ? ` 报告生成时间：${fmtDateTime(report.generated_at)}。` : ""
  )) : null, status === "sealed" ? /* @__PURE__ */ h("div", { style: { marginBottom: 16 } }, /* @__PURE__ */ h(Notice, { tone: "success", title: "已封存 · 仅供工程评审，不替代试模/量产验证" }, "封存正文不可修改；批注与批注版报告为派生数据，不改变封存内容。旧版本与旧报告仍可回放。")) : null, status === "superseded" ? /* @__PURE__ */ h("div", { style: { marginBottom: 16 } }, /* @__PURE__ */ h(Notice, { tone: "info", title: "该版本已被更新版本替代" }, "旧版本保留只读，旧报告仍可打开。", data.superseded_by_id ? "请从“版本差异”切换到最新版本查看当前推荐。" : "")) : null, /* @__PURE__ */ h(Card, { title: "评审与门禁", subtitle: "G0 基线 → G1 方向确认 → G2 工程复核/封存；每个门禁由服务端状态机与角色权限校验。", className: "xs-gates-card" }, /* @__PURE__ */ h("div", { className: "xs-gates" }, /* @__PURE__ */ h("div", { className: "xs-gate" }, /* @__PURE__ */ h("div", { className: "xs-gate__name" }, /* @__PURE__ */ h(Icon, { name: "shield", size: 14 }), " G0 基线"), /* @__PURE__ */ h("div", { className: "xs-gate__status" }, data.baseline_id || baseline.version_label ? /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(Badge, { tone: "success", icon: "check" }, "已确认"), /* @__PURE__ */ h("span", null, baseline.version_label || (baseline.version_no ? `R${baseline.version_no}` : "基线"))) : /* @__PURE__ */ h(Badge, { tone: "warning" }, "未确认")), /* @__PURE__ */ h("div", { className: "xs-gate__meta" }, baseline.confirmed_at ? `确认时间 ${fmtDateTime(baseline.confirmed_at)}` : "方案创建时已绑定基线", baseline.confirmed_by_name ? ` · ${baseline.confirmed_by_name}` : "")), /* @__PURE__ */ h("div", { className: "xs-gate" }, /* @__PURE__ */ h("div", { className: "xs-gate__name" }, /* @__PURE__ */ h(Icon, { name: "checkCircle", size: 14 }), " G1 方向确认"), /* @__PURE__ */ h("div", { className: "xs-gate__status" }, g1.approved_at ? /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(Badge, { tone: status === "awaiting_g1" ? "warning" : "success", icon: "check" }, status === "awaiting_g1" ? "处理中" : g1.approved_by_name || "已通过")) : /* @__PURE__ */ h(Badge, { tone: status === "awaiting_g1" ? "warning" : "neutral" }, status === "awaiting_g1" ? "待 G1 确认" : "尚未确认")), /* @__PURE__ */ h("div", { className: "xs-gate__meta" }, g1.approved_at ? `${fmtDateTime(g1.approved_at)}${g1.approved_by_name ? ` · ${g1.approved_by_name}` : ""}` : "需要材料/工艺工程师或管理员确认推荐方向", g1.comment ? ` · 意见：${g1.comment}` : ""), status === "awaiting_g1" ? /* @__PURE__ */ h("div", { className: "xs-row", style: { marginTop: 8 } }, canG1 ? /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(Button, { size: "sm", variant: "primary", icon: "check", onClick: () => setGate({ gate: "G1", decision: "approved" }) }, "G1 通过"), /* @__PURE__ */ h(Button, { size: "sm", variant: "danger-ghost", icon: "xCircle", onClick: () => setGate({ gate: "G1", decision: "rejected" }) }, "退回")) : /* @__PURE__ */ h("span", { className: "xs-small xs-muted" }, /* @__PURE__ */ h(Icon, { name: "lock", size: 12 }), " 当前角色无权限执行 G1（需材料/工艺工程师或管理员）")) : null), /* @__PURE__ */ h("div", { className: "xs-gate" }, /* @__PURE__ */ h("div", { className: "xs-gate__name" }, /* @__PURE__ */ h(Icon, { name: "shield", size: 14 }), " G2 工程复核 / 封存"), /* @__PURE__ */ h("div", { className: "xs-gate__status" }, status === "sealed" ? /* @__PURE__ */ h(Badge, { tone: "success", icon: "check" }, "已封存") : g2.approved_at ? /* @__PURE__ */ h(Badge, { tone: "success", icon: "check" }, "已通过") : /* @__PURE__ */ h(Badge, { tone: status === "awaiting_g2" ? "warning" : "neutral" }, status === "awaiting_g2" ? "待 G2 复核" : "尚未复核")), /* @__PURE__ */ h("div", { className: "xs-gate__meta" }, g2.approved_at ? `${fmtDateTime(g2.approved_at)}${g2.approved_by_name ? ` · ${g2.approved_by_name}` : ""}` : "通过后自动封存并生成封存版报告（工艺/质量或管理员）", g2.comment ? ` · 意见：${g2.comment}` : "", status === "sealed" && data.sealed_at ? ` · 封存于 ${fmtDateTime(data.sealed_at)}` : ""), status === "awaiting_g2" ? /* @__PURE__ */ h("div", { className: "xs-row", style: { marginTop: 8 } }, canG2 ? /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(Button, { size: "sm", variant: "primary", icon: "check", onClick: () => setGate({ gate: "G2", decision: "approved" }) }, "G2 通过并封存"), /* @__PURE__ */ h(Button, { size: "sm", variant: "danger-ghost", icon: "xCircle", onClick: () => setGate({ gate: "G2", decision: "rejected" }) }, "退回")) : /* @__PURE__ */ h("span", { className: "xs-small xs-muted" }, /* @__PURE__ */ h(Icon, { name: "lock", size: 12 }), " 当前角色无权限执行 G2（需工艺/质量工程师或管理员）")) : null)), status === "rejected" ? /* @__PURE__ */ h("div", { style: { marginTop: 12 } }, /* @__PURE__ */ h(Notice, { tone: "warning" }, "方案已被退回：", g2.approved_at && g2.comment ? `G2 意见：${g2.comment}` : g1.comment ? `G1 意见：${g1.comment}` : "请查看审批记录与需求详情中的阻塞说明", "。旧版本保留；可回到需求继续澄清或重新生成新版本。")) : null), /* @__PURE__ */ h("div", { style: { marginTop: 20 } }, /* @__PURE__ */ h(
    Tabs,
    {
      tabs,
      active: tab,
      onChange: setTab,
      label: "方案详情标签",
      right: report.annotated_url && annotations.length ? /* @__PURE__ */ h(Button, { size: "sm", icon: "external", onClick: () => openReport("annotated") }, "批注版报告") : null
    }
  )), tab === "overview" ? /* @__PURE__ */ h("div", { className: "xs-stack" }, /* @__PURE__ */ h(Card, { title: "方案概览", subtitle: `${currentLabel} · ${data.status_label || SCHEME_STATUS[status] && SCHEME_STATUS[status].label || status} · 匹配度/可信度/成本不是成功率、报价保证` }, data.summary ? /* @__PURE__ */ h("p", { style: { overflowWrap: "anywhere", whiteSpace: "pre-wrap", marginBottom: 12 } }, data.summary) : null, /* @__PURE__ */ h(
    DetailList,
    {
      columns: 3,
      items: [
        { label: "方案版本", value: currentLabel },
        { label: "状态", value: /* @__PURE__ */ h(StatusBadge, { map: SCHEME_STATUS, status, fallback: data.status_label }) },
        { label: "路线", value: data.route_code ? ROUTE_LABELS[data.route_code] || data.route_code : "—" },
        { label: "基线", value: baseline.version_label || (baseline.version_no ? `R${baseline.version_no}` : "—") },
        { label: "可信度", value: confInfo(data.confidence).label },
        { label: "生成人", value: data.created_by_name || "—" },
        { label: "生成时间", value: fmtDateTime(data.created_at) },
        { label: "封存时间", value: data.sealed_at ? fmtDateTime(data.sealed_at) : "—" },
        { label: "父版本", value: data.parent_scheme_id || "—" }
      ]
    }
  ), req.description ? /* @__PURE__ */ h("div", { style: { marginTop: 12 } }, /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "需求描述：", String(req.description).slice(0, 300), String(req.description).length > 300 ? "…" : "")) : null, baseline.change_reason ? /* @__PURE__ */ h("div", { className: "xs-small xs-muted", style: { marginTop: 6 } }, "基线变更原因：", baseline.change_reason) : null), /* @__PURE__ */ h("section", { "aria-labelledby": "xs-candidates-heading" }, /* @__PURE__ */ h("div", { className: "xs-section-title" }, /* @__PURE__ */ h("div", null, /* @__PURE__ */ h("h2", { id: "xs-candidates-heading" }, "候选方案（", candidates.length, "）"), /* @__PURE__ */ h("p", null, "同一路线内候选应有真实差异；证据只支持 1 个时如实说明，不用平均分掩盖硬门槛失败。成本为区间估算（非报价），匹配度为加权覆盖率（非成功率）。")), /* @__PURE__ */ h("div", { className: "xs-section-title__actions" }, /* @__PURE__ */ h(Button, { size: "sm", icon: "refresh", onClick: reloadAll }, "刷新候选"))), candidates.length ? /* @__PURE__ */ h("div", { className: "xs-col xs-col--loose" }, candidates.length === 1 ? /* @__PURE__ */ h(Notice, { tone: "info" }, "仅 1 个候选满足当前硬门槛与证据要求；系统未凑数，也未用平均分掩盖缺口。") : null, candidates.map((c, i) => /* @__PURE__ */ h(CandidateCard, { key: c.id || i, c, index: i, onEvidence: setEvidence, defaultOpen: candidates.length <= 2 && i === 0 }))) : /* @__PURE__ */ h(Card, null, /* @__PURE__ */ h(EmptyState2, { icon: "layers", title: "该方案版本暂无候选", description: "可能是生成未完成或证据不足。可刷新方案，或回到需求详情继续澄清/重新生成。" }))), /* @__PURE__ */ h("div", { ref: annotRef }, /* @__PURE__ */ h(Card, { title: `报告批注（${annotations.length}）`, subtitle: "批注为派生数据，不修改封存正文；可在报告标签中打开批注版报告。" }, canAnnotate ? /* @__PURE__ */ h("div", { className: "xs-col xs-col--tight", style: { marginBottom: 12 } }, /* @__PURE__ */ h("div", { className: "xs-form-grid" }, /* @__PURE__ */ h(Field, { label: "批注内容", htmlFor: "xs-annot-input", required: true, error: annotError && annotError._local ? annotError.message : "" }, /* @__PURE__ */ h(Textarea, { id: "xs-annot-input", rows: 3, value: annotText, onChange: (e) => {
    setAnnotText(e.target.value);
    setAnnotError(null);
  }, placeholder: "例如：请补充 UL 94 1.5mm 的原始 TDS 页面；或第 3 个候选成本口径需说明…" })), /* @__PURE__ */ h(Field, { label: "锚点/位置（可选）", htmlFor: "xs-annot-anchor", hint: "如：章节/候选编号/引用编号，便于对照报告" }, /* @__PURE__ */ h(Input, { id: "xs-annot-anchor", value: annotAnchor, onChange: (e) => setAnnotAnchor(e.target.value), placeholder: "例如：候选 #2 · 覆盖矩阵", maxLength: 200 }))), /* @__PURE__ */ h("div", { className: "xs-row" }, /* @__PURE__ */ h(Button, { icon: "edit", loading: annotBusy, disabled: annotBusy, onClick: submitAnnotation }, "添加批注"), report.annotated_url ? /* @__PURE__ */ h(Button, { icon: "external", onClick: () => openReport("annotated") }, "打开批注版报告") : /* @__PURE__ */ h("span", { className: "xs-small xs-muted" }, "添加批注后，服务端如生成批注版报告可在此打开。")), annotError && !annotError._local ? /* @__PURE__ */ h(Notice, { tone: "danger", title: "添加批注失败" }, errorText(annotError)) : null) : /* @__PURE__ */ h(Notice, { tone: "neutral", title: "当前角色无权限添加批注" }, "可以查看已有批注与方案内容；只读访客不能新增批注。"), !annotations.length ? /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "暂无批注。") : /* @__PURE__ */ h("div", { className: "xs-col xs-col--tight" }, annotations.map((a) => /* @__PURE__ */ h("div", { className: "xs-annotation", key: a.id }, /* @__PURE__ */ h("div", { className: "xs-annotation__meta" }, /* @__PURE__ */ h("span", { className: "xs-strong", style: { color: "var(--xs-color-text-primary)" } }, a.author_name || "评审人"), /* @__PURE__ */ h("span", null, fmtDateTime(a.created_at)), a.anchor ? /* @__PURE__ */ h("span", { className: "xs-tag" }, a.anchor) : null), /* @__PURE__ */ h("div", { className: "xs-small", style: { whiteSpace: "pre-wrap", overflowWrap: "anywhere" } }, a.comment))))))) : null, tab === "evidence" ? /* @__PURE__ */ h("div", { className: "xs-stack" }, /* @__PURE__ */ h(Card, { title: "证据与引用", subtitle: "每条引用绑定资产版本、定位、快照与证据等级；点击在抽屉中查看快照，或打开受控证据页。" }, candidates.every((c) => !(c.evidence || []).length) ? /* @__PURE__ */ h(EmptyState2, { icon: "link", title: "暂无证据引用", description: "该版本尚未返回可核验的证据引用；无引用的定量主张不作为已证实结论，请补充知识或重新生成。", compact: true }) : /* @__PURE__ */ h("div", { className: "xs-col xs-col--loose" }, candidates.map((c, ci) => /* @__PURE__ */ h("div", { key: c.id || ci }, /* @__PURE__ */ h("div", { className: "xs-subsection__title" }, /* @__PURE__ */ h(Badge, { tone: c.is_primary ? "accent" : "neutral" }, "#", c.rank_no || ci + 1), " ", c.title || "候选", /* @__PURE__ */ h("span", { className: "xs-small xs-muted", style: { fontWeight: 400 } }, (c.evidence || []).length, " 条引用")), /* @__PURE__ */ h(EvidenceRows, { evidence: c.evidence, onEvidence: setEvidence })))), report.inline_url ? /* @__PURE__ */ h("div", { style: { marginTop: 12 } }, /* @__PURE__ */ h(Notice, { tone: "info" }, "报告中的引用编号可在“HTML 报告”标签中直接点击；如外链不可达，仍展示本地快照片段并提示需复核。")) : null)) : null, tab === "versions" ? /* @__PURE__ */ h("div", { className: "xs-stack" }, /* @__PURE__ */ h(
    Card,
    {
      title: "版本差异",
      subtitle: "同一需求下的方案版本历史：新版本不覆盖旧版本；父版本/被替代关系保留，旧报告可回放。"
    },
    versions.length ? /* @__PURE__ */ h("div", { className: "xs-matrix-wrap" }, /* @__PURE__ */ h("table", { className: "xs-table" }, /* @__PURE__ */ h("thead", null, /* @__PURE__ */ h("tr", null, /* @__PURE__ */ h("th", { scope: "col" }, "版本"), /* @__PURE__ */ h("th", { scope: "col" }, "状态"), /* @__PURE__ */ h("th", { scope: "col" }, "路线"), /* @__PURE__ */ h("th", { scope: "col" }, "父版本"), /* @__PURE__ */ h("th", { scope: "col" }, "生成时间"), /* @__PURE__ */ h("th", { scope: "col" }, "封存时间"), /* @__PURE__ */ h("th", { scope: "col" }, "操作"))), /* @__PURE__ */ h("tbody", null, versions.map((v) => {
      const isCur = v.id === data.id || v.is_current === true && v.id === data.id;
      const parent = versions.find((x) => x.id === v.parent_scheme_id);
      return /* @__PURE__ */ h("tr", { key: v.id, "aria-selected": isCur ? "true" : void 0 }, /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("span", { className: "xs-strong xs-mono" }, v.version_label || `V${v.version_no}`), isCur ? /* @__PURE__ */ h(Badge, { tone: "accent", className: "" }, "当前查看") : null, v.is_current && !isCur ? /* @__PURE__ */ h(Badge, { tone: "info" }, "当前有效") : null), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h(StatusBadge, { map: SCHEME_STATUS, status: v.status, fallback: v.status_label })), /* @__PURE__ */ h("td", null, v.route_code ? ROUTE_LABELS[v.route_code] || v.route_code : "—"), /* @__PURE__ */ h("td", null, parent ? /* @__PURE__ */ h("a", { href: `#/requirements/${requirementId}/solutions/${parent.id}` }, parent.version_label || `V${parent.version_no}`) : v.parent_scheme_id ? /* @__PURE__ */ h("a", { href: `#/requirements/${requirementId}/solutions/${v.parent_scheme_id}` }, v.parent_scheme_id) : "—"), /* @__PURE__ */ h("td", null, fmtDateTime(v.created_at)), /* @__PURE__ */ h("td", null, v.sealed_at ? fmtDateTime(v.sealed_at) : "—"), /* @__PURE__ */ h("td", null, isCur ? /* @__PURE__ */ h("span", { className: "xs-small xs-muted" }, "当前页") : /* @__PURE__ */ h("a", { className: "xs-btn xs-btn--secondary xs-btn--compact", href: `#/requirements/${requirementId}/solutions/${v.id}` }, "打开该版本")));
    })))) : /* @__PURE__ */ h(EmptyState2, { icon: "flow", title: "暂无版本历史", description: "该方案尚只有一个版本；后续反馈或重新生成会产生新版本并保留旧版。", compact: true }),
    /* @__PURE__ */ h("div", { className: "xs-subsection" }, /* @__PURE__ */ h("div", { className: "xs-subsection__title" }, "当前版本与旧版差异摘要"), /* @__PURE__ */ h("ul", { className: "xs-profile__list" }, /* @__PURE__ */ h("li", null, /* @__PURE__ */ h(Icon, { name: "check", size: 13 }), /* @__PURE__ */ h("span", null, "当前查看 ", currentLabel, "（", data.status_label || status, "），父版本 ", data.parent_scheme_id ? (versions.find((x) => x.id === data.parent_scheme_id) || {}).version_label || data.parent_scheme_id : "无（首版）", "；候选 ", candidates.length, " 个，证据引用 ", candidates.reduce((n, c) => n + (c.evidence || []).length, 0), " 条。")), versions.filter((v) => v.id !== data.id).slice(0, 4).map((v) => /* @__PURE__ */ h("li", { key: v.id }, /* @__PURE__ */ h(Icon, { name: "arrowRight", size: 13 }), /* @__PURE__ */ h("span", null, v.version_label || `V${v.version_no}`, "：", v.status_label || v.status || "—", "，", fmtDateTime(v.created_at), "；", v.parent_scheme_id ? `父版本 ${(versions.find((x) => x.id === v.parent_scheme_id) || {}).version_label || v.parent_scheme_id}` : "首版", "；", v.sealed_at ? "已封存" : "未封存", "。")))), /* @__PURE__ */ h("div", { className: "xs-small xs-muted", style: { marginTop: 6 } }, "逐项差异（新增/删除/变更项）由服务端版本服务计算；本页展示版本关系与关键元数据，旧版内容可通过上方“打开该版本”回放。反馈分诊产生的新方案会在提交反馈后显示链接。"))
  ), feedbackList.length ? /* @__PURE__ */ h(Card, { title: "反馈与版本演进", subtitle: "每次反馈保留记录；产生的新版本/新基线可在此跳转。" }, /* @__PURE__ */ h("div", { className: "xs-col xs-col--tight" }, feedbackList.map((f) => /* @__PURE__ */ h("div", { className: "xs-annotation", key: f.id }, /* @__PURE__ */ h("div", { className: "xs-annotation__meta" }, /* @__PURE__ */ h(Badge, { tone: f.rating && f.rating <= 2 ? "danger" : "neutral" }, f.rating ? `评分 ${f.rating}/5` : "未评分"), /* @__PURE__ */ h(Badge, { tone: "info" }, f.classification_label || FEEDBACK_LABELS[f.classification] || f.classification || "未分类"), f.category ? /* @__PURE__ */ h("span", { className: "xs-tag" }, FEEDBACK_LABELS[f.category] || f.category) : null, /* @__PURE__ */ h("span", null, f.actor_name || "用户", " · ", fmtDateTime(f.created_at))), /* @__PURE__ */ h("div", { className: "xs-small", style: { whiteSpace: "pre-wrap" } }, f.comment || "—"), f.triage_summary ? /* @__PURE__ */ h("div", { className: "xs-small xs-muted", style: { marginTop: 4 } }, "分诊摘要：", f.triage_summary) : null, f.next_action ? /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "下一步：", f.next_action) : null, /* @__PURE__ */ h("div", { className: "xs-row", style: { marginTop: 6 } }, f.new_scheme_id ? /* @__PURE__ */ h("a", { className: "xs-btn xs-btn--secondary xs-btn--compact", href: `#/requirements/${requirementId}/solutions/${f.new_scheme_id}` }, "打开新方案") : null, f.new_baseline_id ? /* @__PURE__ */ h("span", { className: "xs-tag" }, "新基线 ", f.new_baseline_id) : null))))) : null) : null, tab === "report" ? /* @__PURE__ */ h("div", { className: "xs-stack" }, /* @__PURE__ */ h(Card, { title: "HTML 报告", subtitle: "内嵌预览为受控 iframe（sandbox 仅允许弹窗，不开启同源/脚本/表单）；新窗口打开与下载使用服务端受控地址。" }, /* @__PURE__ */ h(
    ReportPreview,
    {
      src: reportSrc,
      title: `方案 ${currentLabel} HTML 报告`,
      height: 640,
      onRetry: () => {
        schemeRes.reload();
        setRepStamp(Date.now());
      },
      onOpen: () => openReport("open"),
      onDownload: () => openReport("download"),
      emptyText: reportAvailable ? "报告暂未返回预览地址" : "报告尚未生成",
      note: "报告版本与方案版本绑定；封存后正文不可修改，批注为派生数据。报告中的引用编号可点击，不可达时展示本地快照。"
    }
  ), /* @__PURE__ */ h("div", { className: "xs-row", style: { marginTop: 12 } }, /* @__PURE__ */ h(Button, { variant: "primary", icon: "external", onClick: () => openReport("open"), disabled: !reportAvailable || !canOpen }, "新窗口 / 默认浏览器打开"), /* @__PURE__ */ h(Button, { icon: "download", onClick: () => openReport("download"), disabled: !reportAvailable || !canOpen }, "下载 HTML"), report.annotated_url ? /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(Button, { icon: "edit", onClick: () => openReport("annotated") }, "打开批注版报告"), /* @__PURE__ */ h(Button, { icon: "download", onClick: () => openReport("annotatedDownload") }, "下载批注版")) : null, /* @__PURE__ */ h(Button, { icon: "refresh", onClick: () => {
    schemeRes.reload();
    setRepStamp(Date.now());
  } }, "重新生成/重试加载")), !canOpen && reportAvailable ? /* @__PURE__ */ h("div", { style: { marginTop: 8 } }, /* @__PURE__ */ h(Notice, { tone: "warning" }, "当前账号无查看报告权限（需要 schemes.read）。")) : null, /* @__PURE__ */ h("div", { className: "xs-subsection" }, /* @__PURE__ */ h("div", { className: "xs-subsection__title" }, "报告元数据"), /* @__PURE__ */ h(
    DetailList,
    {
      columns: 2,
      items: [
        { label: "报告版本", value: currentLabel },
        { label: "是否封存", value: status === "sealed" ? "已封存（封存版报告）" : "草案 · 待评审" },
        { label: "生成时间", value: report.generated_at ? fmtDateTime(report.generated_at) : "—" },
        { label: "内容哈希", value: report.content_hash || "—" },
        { label: "模板版本", value: report.template_version || "—" },
        { label: "证据引用数", value: String(candidates.reduce((n, c) => n + (c.evidence || []).length, 0)) }
      ]
    }
  )), reportAvailable && !report.annotated_url ? /* @__PURE__ */ h("div", { className: "xs-small xs-muted", style: { marginTop: 8 } }, "批注版报告在添加批注后由服务端生成（派生版本，不覆盖原始报告）；当前尚未提供批注版地址。") : null)) : null, tab === "feedback" ? /* @__PURE__ */ h("div", { className: "xs-stack" }, /* @__PURE__ */ h(Card, { title: "提交反馈", subtitle: "不满意/我要调整：反馈经分诊后路由到澄清、重匹配、R2 优化、R3 补证或证据复核，并生成新版本或新基线；旧版本保留只读。" }, !canFeedback ? /* @__PURE__ */ h("div", { style: { marginBottom: 12 } }, /* @__PURE__ */ h(Notice, { tone: "warning", title: "当前状态下不可提交反馈" }, status === "rejected" ? "方案已被退回，无需再提交反馈；请按退回意见调整后重新生成。" : "当前角色无反馈权限，或方案状态不允许反馈（例如待 G1 前的草稿）。")) : null, /* @__PURE__ */ h("div", { className: "xs-feedback-grid" }, /* @__PURE__ */ h(Field, { label: "总体评分（1–5，可选）", htmlFor: "xs-fb-rating", hint: "1 很不满意 · 5 非常满意；评分用于质量追踪，不构成验收结论" }, /* @__PURE__ */ h("div", { className: "xs-rating", id: "xs-fb-rating", role: "group", "aria-label": "总体评分" }, [
    [1, "很不满意"],
    [2, "不满意"],
    [3, "一般"],
    [4, "满意"],
    [5, "非常满意"]
  ].map(([v, l]) => /* @__PURE__ */ h(
    "button",
    {
      key: v,
      type: "button",
      className: "xs-rating__btn",
      "aria-pressed": fb.rating === v ? "true" : "false",
      "aria-label": `${v} 分 ${l}`,
      disabled: !canFeedback || fbBusy,
      onClick: () => setFb((f) => ({ ...f, rating: f.rating === v ? 0 : v }))
    },
    /* @__PURE__ */ h(Icon, { name: "star", size: 16 }),
    /* @__PURE__ */ h("span", null, v, " · ", l)
  )))), /* @__PURE__ */ h(Field, { label: "反馈分类", htmlFor: "xs-fb-category", required: true, hint: "选择最接近的场景；分诊路由由服务端分类结果决定，不直接改基线/方案" }, /* @__PURE__ */ h(Select, { id: "xs-fb-category", value: fb.category, disabled: !canFeedback || fbBusy, onChange: (e) => {
    const v = e.target.value;
    setFb((f) => ({ ...f, category: v, confirm_update: v === "REQUIREMENT_CHANGE" ? f.confirm_update : false }));
    setFbError(null);
  } }, /* @__PURE__ */ h("option", { value: "" }, "请选择反馈分类…"), FEEDBACK_CATEGORIES.map(([v, l]) => /* @__PURE__ */ h("option", { key: v, value: v }, l)))), /* @__PURE__ */ h(Field, { label: "相关候选（可选）", htmlFor: "xs-fb-candidate", hint: "用于同基体优化/更换产品时定位候选", className: "xs-field--full" }, /* @__PURE__ */ h(Select, { id: "xs-fb-candidate", value: fb.candidate_id, disabled: !canFeedback || fbBusy, onChange: (e) => setFb((f) => ({ ...f, candidate_id: e.target.value })) }, /* @__PURE__ */ h("option", { value: "" }, "不指定候选"), candidates.map((c) => /* @__PURE__ */ h("option", { key: c.id, value: c.id }, "#", c.rank_no || "?", " ", c.title || "候选", "（", ROUTE_LABELS[c.route_code] || c.route_code || "", "）")))), /* @__PURE__ */ h(Field, { label: "反馈说明", htmlFor: "xs-fb-comment", required: true, className: "xs-field--full", error: fbError && fbError._local ? fbError.message : "" }, /* @__PURE__ */ h(Textarea, { id: "xs-fb-comment", rows: 4, value: fb.comment, disabled: !canFeedback || fbBusy, onChange: (e) => {
    setFb((f) => ({ ...f, comment: e.target.value }));
    setFbError(null);
  }, placeholder: "请描述哪里不满意或需要调整，以及期望结果…" })), /* @__PURE__ */ h(Field, { label: "试模/试验结果（可选）", htmlFor: "xs-fb-trial", className: "xs-field--full", hint: "如：缺口冲击实测 7.2 kJ/m²；UL 94 1.5mm 未通过；表面浮纤…" }, /* @__PURE__ */ h(Textarea, { id: "xs-fb-trial", rows: 2, value: fb.trial_result, disabled: !canFeedback || fbBusy, onChange: (e) => setFb((f) => ({ ...f, trial_result: e.target.value })), placeholder: "记录实际试模/测试数据与条件，便于分诊与证据核验" })), fb.category === "REQUIREMENT_CHANGE" ? /* @__PURE__ */ h("div", { className: "xs-field--full", style: { gridColumn: "1 / -1" } }, /* @__PURE__ */ h(Field, { label: "新要求 / 约束变更说明", htmlFor: "xs-fb-newreq", required: true, hint: "用于分诊、审计与影响说明；若要真正更新基线并重算，还必须在下方填写结构化约束（目标属性 + 运算符 + 数值 + 测试条件）。" }, /* @__PURE__ */ h(Textarea, { id: "xs-fb-newreq", rows: 3, value: fb.new_requirement, disabled: !canFeedback || fbBusy, onChange: (e) => {
    setFb((f) => ({ ...f, new_requirement: e.target.value }));
    setFbError(null);
  }, placeholder: "例如：UL 94 提升为 V-0 @1.5mm；缺口冲击 ≥8 kJ/m²（23℃）；热老化 120℃ 1000h 保持率 ≥80%…" })), /* @__PURE__ */ h("div", { className: "xs-subsection__title", style: { marginTop: 8 } }, /* @__PURE__ */ h(Icon, { name: "shield", size: 14 }), " 结构化约束变更（用于更新基线并重算）", /* @__PURE__ */ h("span", { className: "xs-small xs-muted", style: { fontWeight: 400 } }, "受控物性字典 · 最多 3 条 · 未填写的约束不会被写入")), /* @__PURE__ */ h("div", { className: "xs-col xs-col--tight", style: { marginBottom: 8 } }, (fb.constraints || []).map((row, idx) => /* @__PURE__ */ h(
    ConstraintRowEditor,
    {
      key: idx,
      row,
      index: idx,
      disabled: !canFeedback || fbBusy,
      canRemove: (fb.constraints || []).length > 1,
      onChange: (next) => {
        setFb((f) => ({ ...f, constraints: f.constraints.map((r, i) => i === idx ? next : r) }));
        setFbError(null);
      },
      onRemove: () => {
        setFb((f) => ({ ...f, constraints: f.constraints.filter((_, i) => i !== idx) }));
        setFbError(null);
      }
    }
  ))), /* @__PURE__ */ h("div", { className: "xs-row", style: { marginBottom: 10 } }, /* @__PURE__ */ h(
    Button,
    {
      size: "sm",
      icon: "plus",
      disabled: !canFeedback || fbBusy || (fb.constraints || []).length >= 3,
      onClick: () => setFb((f) => ({ ...f, constraints: [...f.constraints, newConstraintRow("ul94")] }))
    },
    "添加约束"
  ), /* @__PURE__ */ h("span", { className: "xs-small xs-muted" }, "例如：UL 94 · eq · V-0，厚度 1.5mm；缺口冲击 · ≥ · 8 kJ/m²，温度 23℃。")), /* @__PURE__ */ h(
    Checkbox,
    {
      id: "xs-fb-confirm-update",
      checked: fb.confirm_update,
      disabled: !canFeedback || fbBusy,
      onChange: (v) => {
        setFb((f) => ({ ...f, confirm_update: v }));
        setFbError(null);
      },
      label: "确认按新要求更新基线并重算",
      hint: "勾选后提交才会新建基线版本、重新 G0 并生成关联旧方案的新方案版本；旧基线、旧方案与旧报告保留只读。未勾选时只做分诊并返回待确认与影响分析。"
    }
  ), /* @__PURE__ */ h("div", { style: { marginTop: 6 } }, /* @__PURE__ */ h(Notice, { tone: "warning", title: "基线变更前请确认" }, "该操作会以新约束更新当前基线（旧基线不原地修改）并重算方案；若新约束缺少必需测试条件（如阻燃厚度、热老化温度/时长/介质），服务端会拒绝并不产生任何变更。"))) : null), /* @__PURE__ */ h("div", { className: "xs-row", style: { marginTop: 8 } }, /* @__PURE__ */ h(Button, { variant: "primary", icon: "send", loading: fbBusy, disabled: !canFeedback || fbBusy, onClick: () => submitFeedback() }, "提交反馈并分诊"), /* @__PURE__ */ h("span", { className: "xs-small xs-muted" }, "提交后会保留本版本；如产生新版本，将显示版本链接，不会覆盖旧快照。")), fbError && !fbError._local ? /* @__PURE__ */ h("div", { style: { marginTop: 12 } }, /* @__PURE__ */ h(Notice, { tone: "danger", title: "提交反馈失败" }, errorText(fbError), errorMeta(fbError) ? /* @__PURE__ */ h("div", { className: "xs-small xs-mono" }, errorMeta(fbError)) : null)) : null), fbResult ? /* @__PURE__ */ h(Card, { title: "分诊结果", subtitle: "由反馈分诊服务输出；不会直接改写已封存方案或基线。", className: "xs-fb-result" }, /* @__PURE__ */ h("div", { className: "xs-stack xs-stack--sm" }, /* @__PURE__ */ h("div", { className: "xs-row" }, triClass ? /* @__PURE__ */ h(Badge, { tone: "info" }, triClassLabel) : null, triRoute ? /* @__PURE__ */ h("span", { className: "xs-tag" }, "路由至 ", String(triRoute)) : null, triNewScheme ? /* @__PURE__ */ h(Badge, { tone: "success" }, "已生成新方案") : triNewBaseline ? /* @__PURE__ */ h(Badge, { tone: "success" }, "已生成新基线") : /* @__PURE__ */ h(Badge, { tone: "neutral" }, "未生成新版本"), triResultStatus ? /* @__PURE__ */ h("span", { className: "xs-tag" }, "需求状态：", triResultStatus) : null), triSummary ? /* @__PURE__ */ h("p", { style: { overflowWrap: "anywhere" } }, triSummary) : null, triFailure ? /* @__PURE__ */ h(Notice, { tone: "warning", title: "自动重算未完成" }, triFailure.message || triFailure.code || objText(triFailure), triFailure.code === "EXTERNAL_AUTHORIZATION_REQUIRED" || triImpact && triImpact.authorize_external_required ? "：需显式授权库外探索（R3）；可在需求详情重新生成方案并授权，旧版本保持不变。" : triFailure.code === "EVIDENCE_INSUFFICIENT" ? "：证据不足，系统不会编造引用或降低硬门槛；可补充知识/调整约束后重试。" : "") : null, triFollow && triFollow.length ? /* @__PURE__ */ h(Notice, { tone: "info", title: triNext === "confirm_baseline_change" ? "需确认后才能生成新基线/新版本" : "后续建议" }, /* @__PURE__ */ h("ul", { className: "xs-small", style: { paddingLeft: 16, listStyle: "disc" } }, triFollow.map((x, i) => /* @__PURE__ */ h("li", { key: i }, typeof x === "string" ? x : objText(x))))) : null, triNext ? /* @__PURE__ */ h(Notice, { tone: "info", title: "下一步" }, triNext === "confirm_baseline_change" ? "需求变更待确认（confirm_baseline_change）：确认前未修改旧基线/旧方案，也未生成新版本。请在下方“按新要求确认并重算”中明确确认。" : triNext === "no_action" ? "仅记录本次反馈，不修改需求、基线、方案或报告。" : `服务端下一步动作：${triNext}`) : null, triImpact ? /* @__PURE__ */ h("div", null, /* @__PURE__ */ h("div", { className: "xs-subsection__title" }, "影响分析"), /* @__PURE__ */ h("ul", { className: "xs-profile__list" }, TRI_IMPACT_KEYS.filter((k) => triImpact[k] !== void 0 && triImpact[k] !== null && triImpact[k] !== "").map((k) => /* @__PURE__ */ h("li", { key: k }, /* @__PURE__ */ h(Icon, { name: "arrowRight", size: 13 }), /* @__PURE__ */ h("span", null, /* @__PURE__ */ h("strong", null, TRI_IMPACT_LABELS[k] || k), "：", typeof triImpact[k] === "boolean" ? triImpact[k] ? "是" : "否" : objText(triImpact[k])))))) : null, /* @__PURE__ */ h("div", { className: "xs-row" }, triNewScheme ? /* @__PURE__ */ h("a", { className: "xs-btn xs-btn--primary xs-btn--compact", href: `#/requirements/${requirementId}/solutions/${triNewScheme}` }, "打开新方案版本") : null, triCanConfirm && !triNewScheme && !fb.confirm_update ? /* @__PURE__ */ h(
    Button,
    {
      variant: "primary",
      size: "sm",
      icon: "refresh",
      loading: fbBusy,
      disabled: !canFeedback || fbBusy,
      onClick: () => submitFeedback({ confirmUpdate: true })
    },
    "按新要求确认并重算"
  ) : null, triNewBaseline ? /* @__PURE__ */ h("span", { className: "xs-tag" }, "新基线：", triNewBaseline) : null, /* @__PURE__ */ h(Button, { size: "sm", icon: "refresh", onClick: reloadAll }, "刷新本页（含版本与反馈）"), /* @__PURE__ */ h("a", { className: "xs-btn xs-btn--ghost xs-btn--compact", href: `#/requirements/${requirementId}` }, "返回需求查看新基线/新版本")), /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "当前仍停留在原版本 ", currentLabel, " 的只读页面；旧版本与旧报告继续可打开。"), triCanConfirm && !triNewScheme ? /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "“按新要求确认并重算”会使用上方已填写的结构化约束重新提交反馈并确认基线变更；若约束不完整会提示具体缺项，不会产生任何变更。") : null, !triNewScheme && !triNewBaseline ? /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "本次反馈未生成新方案/新基线；可依据“下一步”继续操作，或在需求详情重新生成方案。") : null)) : null, feedbackList.length ? /* @__PURE__ */ h(Card, { title: `历史反馈（${feedbackList.length}）`, subtitle: "本方案版本的所有反馈与分诊结果（不覆盖）。" }, /* @__PURE__ */ h("div", { className: "xs-col xs-col--tight" }, feedbackList.map((f) => /* @__PURE__ */ h("div", { className: "xs-annotation", key: f.id }, /* @__PURE__ */ h("div", { className: "xs-annotation__meta" }, /* @__PURE__ */ h(Badge, { tone: f.rating && f.rating <= 2 ? "danger" : "neutral" }, f.rating ? `评分 ${f.rating}/5` : "未评分"), /* @__PURE__ */ h(Badge, { tone: "info" }, f.classification_label || FEEDBACK_LABELS[f.classification] || f.classification || "未分类"), f.category ? /* @__PURE__ */ h("span", { className: "xs-tag" }, FEEDBACK_LABELS[f.category] || f.category) : null, /* @__PURE__ */ h("span", null, f.actor_name || "用户", " · ", fmtDateTime(f.created_at))), /* @__PURE__ */ h("div", { className: "xs-small", style: { whiteSpace: "pre-wrap", overflowWrap: "anywhere" } }, f.comment || "—"), f.trial_result && typeof f.trial_result === "object" && Object.keys(f.trial_result).length ? /* @__PURE__ */ h("div", { className: "xs-small xs-muted", style: { marginTop: 4 } }, "试模/试验：", objText(f.trial_result)) : null, f.triage_summary ? /* @__PURE__ */ h("div", { className: "xs-small xs-muted", style: { marginTop: 4 } }, "分诊：", f.triage_summary) : null, f.next_action ? /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "下一步：", f.next_action) : null, /* @__PURE__ */ h("div", { className: "xs-row", style: { marginTop: 6 } }, f.new_scheme_id ? /* @__PURE__ */ h("a", { className: "xs-btn xs-btn--secondary xs-btn--compact", href: `#/requirements/${requirementId}/solutions/${f.new_scheme_id}` }, "打开新方案") : null, f.new_baseline_id ? /* @__PURE__ */ h("span", { className: "xs-tag" }, "新基线 ", f.new_baseline_id) : null))))) : null) : null, /* @__PURE__ */ h(EvidenceDrawer, { evidence, onClose: () => setEvidence(null) }), /* @__PURE__ */ h(
    GateModal,
    {
      gate: gate ? gate.gate : "",
      decision: gate ? gate.decision : "",
      scheme: data,
      onClose: () => setGate(null),
      onDone: onGateDone
    }
  ));
}
function navigateBack(ctx, requirementId) {
  ctx.navigate(`/requirements/${requirementId}`);
}

// plugins/xiaosu-workbench/client/src/pages/KnowledgePage.jsx
var import_react10 = require("react");
var ASSET_TYPES_MAP = ASSET_TYPES;
var ASSET_TYPE_LABELS = ASSET_TYPES;
var CLASS_TONE = { public: "neutral", internal: "info", confidential: "warning", restricted: "danger" };
var SYNC_LABELS = { local_only: "仅本地", pending: "待同步", synced: "已同步", failed: "同步失败" };
var SYNC_TONE = { local_only: "neutral", pending: "warning", synced: "success", failed: "danger" };
var ACTION_META = {
  approve: { title: "通过审核", label: "通过审核", bodyKey: "comment", required: false, tone: "primary", placeholder: "可填写审核意见（将写入审核记录与审计）…", hint: "通过后资产进入“已审核待发布”，仍需发布才对外可检索；高风险内容要求审核人 ≠ 上传人。" },
  reject: { title: "驳回审核", label: "确认驳回", bodyKey: "comment", required: true, tone: "danger", placeholder: "请填写驳回原因与需要补充/修正的内容…", hint: "驳回原因必填；资产不会对外检索，上传人可修正后重新提交版本。" },
  publish: { title: "发布知识资产", label: "确认发布", bodyKey: "comment", required: false, tone: "primary", placeholder: "可填写发布说明（可选）…", hint: "发布生成不可变新版本并对外可检索；旧版保留供已封存报告引用。" },
  retire: { title: "退役知识资产", label: "确认退役", bodyKey: "reason", required: true, tone: "danger", placeholder: "请填写退役原因（将写入审计）…", hint: "退役后退出默认检索；历史引用与旧版报告仍保留。" },
  rollback: { title: "回滚到该版本", label: "确认回滚", bodyKey: "reason", required: true, tone: "danger", placeholder: "请填写回滚原因（将写入审计）…", hint: "回滚会生成新版本并重建检索映射，不覆盖历史版本。" },
  "retry-sync": { title: "重试 WeKnora 同步", label: "重试同步", bodyKey: "", required: false, tone: "primary", noInput: true, hint: "仅重试同步，不改变资产状态与版本；WeKnora 不可用时保持本地证据并显式降级。" },
  reparse: { title: "重新解析", label: "重新解析", bodyKey: "", required: false, tone: "primary", noInput: true, hint: "重新解析原件并重建片段；不会发布或改变审核状态。" }
};
function parseTags(s) {
  return String(s || "").split(/[,，;；\s]+/).map((x) => x.trim()).filter(Boolean);
}
function UploadModal({ open, ctx, onClose, onDone }) {
  const [form, setForm] = (0, import_react10.useState)({ title: "", asset_type: "tds", classification: "internal", license: "", source_url: "", valid_from: "", valid_to: "", tags: "", product_id: "" });
  const [file, setFile] = (0, import_react10.useState)(null);
  const [progress, setProgress] = (0, import_react10.useState)(0);
  const [busy, setBusy] = (0, import_react10.useState)(false);
  const [error, setError] = (0, import_react10.useState)(null);
  const [result, setResult] = (0, import_react10.useState)(null);
  const [products, setProducts] = (0, import_react10.useState)([]);
  const [drag, setDrag] = (0, import_react10.useState)(false);
  const inputRef = (0, import_react10.useRef)(null);
  const idemRef = (0, import_react10.useRef)(null);
  (0, import_react10.useEffect)(() => {
    if (!open) return;
    setForm({ title: "", asset_type: "tds", classification: "internal", license: "", source_url: "", valid_from: "", valid_to: "", tags: "", product_id: "" });
    setFile(null);
    setProgress(0);
    setBusy(false);
    setError(null);
    setResult(null);
    idemRef.current = null;
    api.mdList("products", { page_size: 100 }).then((d) => setProducts(listOf(d))).catch(() => setProducts([]));
  }, [open]);
  const pickFile = (f) => {
    if (!f) return;
    const ext = (f.name.split(".").pop() || "").toLowerCase();
    if (!["pdf", "docx", "xlsx", "xls", "pptx", "txt", "md", "csv", "html", "htm", "png", "jpg", "jpeg", "webp"].includes(ext)) {
      setError({ _local: true, message: `不支持的文件类型 .${ext}；支持 PDF/DOCX/XLSX/XLS/PPTX/TXT/MD/CSV/HTML/图片` });
      return;
    }
    if (f.size > 50 * 1024 * 1024) {
      setError({ _local: true, message: "文件超过 50 MB 上限，请拆分或压缩后上传" });
      return;
    }
    setFile(f);
    setError(null);
  };
  const submit = async () => {
    if (busy) return;
    const errs = {};
    if (!form.title.trim()) errs.title = "标题必填";
    if (!form.asset_type) errs.asset_type = "请选择资料类型";
    if (!form.file && !file) errs.file = "请选择要上传的原件文件";
    if (form.source_url && !/^https?:\/\/[^\s]+$/i.test(form.source_url.trim())) errs.source_url = "来源链接需为 http(s) URL";
    if (form.valid_from && form.valid_to && form.valid_from > form.valid_to) errs.valid_to = "失效日期不能早于生效日期";
    if (Object.keys(errs).length) {
      setError({ _local: true, message: Object.values(errs)[0], fields: errs });
      return;
    }
    setBusy(true);
    setError(null);
    setProgress(0);
    if (!idemRef.current) idemRef.current = genKey("knowledge");
    try {
      const fields2 = {
        title: form.title.trim(),
        asset_type: form.asset_type,
        classification: form.classification,
        license: form.license.trim(),
        source_url: form.source_url.trim(),
        valid_from: form.valid_from || void 0,
        valid_to: form.valid_to || void 0,
        tags: parseTags(form.tags).join(","),
        product_id: form.product_id || void 0
      };
      const res = await api.uploadKnowledgeAsset(fields2, file, (p) => setProgress(p), idemRef.current);
      idemRef.current = null;
      setResult(res || {});
      ctx.toast("success", "知识文档已上传并解析；请查看详情并按需审核发布");
      if (onDone) onDone(res || {});
    } catch (e) {
      setError(e);
      ctx.toast("error", `上传失败：${errorText(e)}`, { error: e });
    } finally {
      setBusy(false);
    }
  };
  const fields = error && error._local && error.fields || {};
  if (result) {
    return /* @__PURE__ */ h(
      Modal,
      {
        open,
        title: "上传结果",
        subtitle: "原件已保存并尝试解析；未审核发布前不会进入正式检索",
        size: "wide",
        icon: "checkCircle",
        onClose,
        footer: /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(
          Button,
          {
            variant: "primary",
            icon: "eye",
            onClick: () => {
              if (onDone) onDone(result, true);
              onClose();
            }
          },
          "查看文档详情"
        ), /* @__PURE__ */ h(Button, { onClick: onClose }, "关闭"))
      },
      /* @__PURE__ */ h("div", { className: "xs-stack xs-stack--sm" }, /* @__PURE__ */ h(Notice, { tone: result.parse_error ? "warning" : "success", title: result.parse_error ? "已上传，但解析存在问题" : "上传成功" }, "《", result.title || form.title, "》 v", result.version_no || 1, " · 当前状态：", result.status_label || result.status || "—", result.parse_error ? `；解析错误：${result.parse_error}` : ""), /* @__PURE__ */ h(
        DetailList,
        {
          columns: 2,
          items: [
            { label: "资产编号", value: result.asset_key || "—" },
            { label: "类型", value: result.asset_type_label || ASSET_TYPE_LABELS[result.asset_type] || result.asset_type },
            { label: "密级", value: result.classification_label || CLASSIFICATIONS[result.classification] || result.classification },
            { label: "可检索片段", value: `${result.chunk_count ?? (result.chunks || []).length} 段` },
            { label: "解析警告", value: (result.parse_warnings || result.warnings || []).length ? (result.parse_warnings || result.warnings).join("；") : "无", wide: true },
            { label: "同步状态", value: result.sync_status_label || SYNC_LABELS[result.sync_status] || result.sync_status || "—" }
          ]
        }
      ), /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "下一步：在文档详情中确认解析内容；由有审核权限的同事通过审核并发布后，才会参与正式检索。WeKnora 未配置/不可用时使用本地证据并显式标注降级。"))
    );
  }
  return /* @__PURE__ */ h(
    Modal,
    {
      open,
      title: "上传知识文档",
      subtitle: "上传原件并解析为可检索片段；上传后进入待审核/待校对状态，发布前不参与正式检索",
      size: "wide",
      icon: "upload",
      onClose: () => !busy && onClose(),
      dirty: !busy && !!(form.title || file),
      footer: /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(Button, { onClick: onClose, disabled: busy }, "取消"), /* @__PURE__ */ h(Button, { variant: "primary", icon: "upload", loading: busy, disabled: busy, onClick: submit }, busy ? `上传中 ${progress}%` : "上传并解析"))
    },
    /* @__PURE__ */ h("div", { className: "xs-stack xs-stack--sm" }, /* @__PURE__ */ h(Notice, { tone: "info", title: "解析与发布说明" }, "支持 PDF/DOCX/XLSX/XLS/PPTX/TXT/MD/CSV/HTML/图片；上传即保存原件并尝试解析。图片依赖可选 OCR，未启用时会提示请人工补全。发布前需审核并通过元数据/许可/内容完整性校验。"), /* @__PURE__ */ h("div", { className: "xs-form-grid" }, /* @__PURE__ */ h(Field, { label: "标题", htmlFor: "xs-ku-title", required: true, error: fields.title, className: "xs-field--full" }, /* @__PURE__ */ h(Input, { id: "xs-ku-title", value: form.title, invalid: !!fields.title, onChange: (e) => {
      setForm((f) => ({ ...f, title: e.target.value }));
      setError(null);
    }, placeholder: "例如：XX 牌号 PA66-GF30 TDS（2026 版）", autoFocus: true, "data-autofocus": "true" })), /* @__PURE__ */ h(Field, { label: "资料类型", htmlFor: "xs-ku-type", required: true, error: fields.asset_type }, /* @__PURE__ */ h(Select, { id: "xs-ku-type", value: form.asset_type, onChange: (e) => setForm((f) => ({ ...f, asset_type: e.target.value })) }, Object.keys(ASSET_TYPES_MAP).map((k) => /* @__PURE__ */ h("option", { key: k, value: k }, ASSET_TYPES_MAP[k])))), /* @__PURE__ */ h(Field, { label: "密级 / 可见范围", htmlFor: "xs-ku-class", required: true, hint: "受控/机密属于高风险，内部演示需双人审核（审核人≠上传人）" }, /* @__PURE__ */ h(Select, { id: "xs-ku-class", value: form.classification, onChange: (e) => setForm((f) => ({ ...f, classification: e.target.value })) }, (Object.keys(CLASSIFICATIONS) || []).map((k) => /* @__PURE__ */ h("option", { key: k, value: k }, CLASSIFICATIONS[k])))), /* @__PURE__ */ h(Field, { label: "许可 / 授权说明", htmlFor: "xs-ku-license", hint: "未登记许可或“unknown”会阻止发布；请据实填写" }, /* @__PURE__ */ h(Input, { id: "xs-ku-license", value: form.license, onChange: (e) => setForm((f) => ({ ...f, license: e.target.value })), placeholder: "例如：供应商授权公开资料 / 内部使用 / CC-BY-4.0" })), /* @__PURE__ */ h(Field, { label: "来源 URL", htmlFor: "xs-ku-source", error: fields.source_url, hint: "仅 http(s)；专利/标准建议填写官方来源" }, /* @__PURE__ */ h(Input, { id: "xs-ku-source", value: form.source_url, invalid: !!fields.source_url, onChange: (e) => {
      setForm((f) => ({ ...f, source_url: e.target.value }));
      setError(null);
    }, placeholder: "https://…", inputMode: "url" })), /* @__PURE__ */ h(Field, { label: "生效日期", htmlFor: "xs-ku-from" }, /* @__PURE__ */ h(Input, { id: "xs-ku-from", type: "date", value: form.valid_from, onChange: (e) => setForm((f) => ({ ...f, valid_from: e.target.value })) })), /* @__PURE__ */ h(Field, { label: "失效日期", htmlFor: "xs-ku-to", error: fields.valid_to }, /* @__PURE__ */ h(Input, { id: "xs-ku-to", type: "date", value: form.valid_to, invalid: !!fields.valid_to, min: form.valid_from || void 0, onChange: (e) => setForm((f) => ({ ...f, valid_to: e.target.value })) })), /* @__PURE__ */ h(Field, { label: "标签", htmlFor: "xs-ku-tags", hint: "逗号或空格分隔，用于检索与分类" }, /* @__PURE__ */ h(Input, { id: "xs-ku-tags", value: form.tags, onChange: (e) => setForm((f) => ({ ...f, tags: e.target.value })), placeholder: "例如：PA66, 阻燃, 家电" })), /* @__PURE__ */ h(Field, { label: "关联产品（可选）", htmlFor: "xs-ku-product", hint: products.length ? "关联后可在产品详情与以图找品中引用" : "无可用产品列表时可不选；待产品发布后再关联" }, /* @__PURE__ */ h(Select, { id: "xs-ku-product", value: form.product_id, onChange: (e) => setForm((f) => ({ ...f, product_id: e.target.value })) }, /* @__PURE__ */ h("option", { value: "" }, "不关联产品"), products.map((p) => /* @__PURE__ */ h("option", { key: p.id, value: p.id }, p.name || p.grade_code || p.id))))), /* @__PURE__ */ h(
      "div",
      {
        className: cx("xs-dropzone", drag ? "is-drag" : ""),
        role: "button",
        tabIndex: 0,
        onClick: () => inputRef.current && inputRef.current.click(),
        onKeyDown: (e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            inputRef.current && inputRef.current.click();
          }
        },
        onDragOver: (e) => {
          e.preventDefault();
          setDrag(true);
        },
        onDragLeave: () => setDrag(false),
        onDrop: (e) => {
          e.preventDefault();
          setDrag(false);
          pickFile(e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0]);
        }
      },
      /* @__PURE__ */ h(
        "input",
        {
          ref: inputRef,
          type: "file",
          accept: ".pdf,.docx,.xlsx,.xls,.pptx,.txt,.md,.csv,.html,.htm,.png,.jpg,.jpeg,.webp",
          onClick: (e) => e.stopPropagation(),
          onChange: (e) => {
            pickFile(e.target.files && e.target.files[0]);
            e.target.value = "";
          },
          "aria-label": "选择要上传的知识文档原件"
        }
      ),
      /* @__PURE__ */ h("span", { className: "xs-dropzone__title" }, /* @__PURE__ */ h(Icon, { name: "upload", size: 16 }), " ", file ? `已选择：${file.name}` : "点击选择或拖拽原件到此处"),
      /* @__PURE__ */ h("span", { className: "xs-dropzone__hint" }, file ? `${fmtBytes(file.size)} · 点击可重新选择` : "PDF / DOCX / XLSX / XLS / PPTX / TXT / MD / CSV / HTML / 图片，单个 ≤ 50 MB"),
      fields.file ? /* @__PURE__ */ h("span", { className: "xs-field__error" }, fields.file) : null
    ), busy ? /* @__PURE__ */ h("div", null, /* @__PURE__ */ h(Progress, { value: progress, label: "正在上传原件…" })) : null, error && !error._local ? /* @__PURE__ */ h(ErrorState, { error, title: "上传失败", compact: true, onRetry: submit }) : null, result && (result.parse_warnings || result.warnings || []).length ? /* @__PURE__ */ h(Notice, { tone: "warning", title: "解析提示" }, (result.parse_warnings || result.warnings).join("；")) : null)
  );
}
function ActionModal({ action, asset, ctx, onClose, onDone }) {
  const meta = action ? ACTION_META[action] : null;
  const [text, setText] = (0, import_react10.useState)("");
  const [busy, setBusy] = (0, import_react10.useState)(false);
  const [error, setError] = (0, import_react10.useState)(null);
  (0, import_react10.useEffect)(() => {
    if (action) {
      setText("");
      setError(null);
      setBusy(false);
    }
  }, [action, asset && asset.id]);
  if (!action || !asset || !meta) return null;
  const submit = async () => {
    if (busy) return;
    if (meta.required && !text.trim()) {
      setError({ _local: true, message: "请填写原因/意见（必填）" });
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const body = meta.noInput ? {} : { [meta.bodyKey]: text.trim() };
      const res = await api.knowledgeAction(asset.id, action, body);
      ctx.toast("success", `${meta.title.replace(/^确认/, "")}：操作成功`);
      onDone(action, res || {});
    } catch (e) {
      setError(e);
      if (e && e.status === 409) {
        try {
        } catch (e2) {
        }
      }
    } finally {
      setBusy(false);
    }
  };
  const extra = [];
  if (action === "publish" && (asset.publish_blockers || []).length) {
    extra.push(
      /* @__PURE__ */ h(Notice, { tone: "danger", title: "发布阻断项", key: "blockers" }, /* @__PURE__ */ h("ul", { className: "xs-small" }, (asset.publish_blockers || []).map((b, i) => /* @__PURE__ */ h("li", { key: i }, "· ", b.field || "字段", "：", b.reason || b.message || "校验未通过"))), /* @__PURE__ */ h("div", { className: "xs-small", style: { marginTop: 4 } }, "阻断项未修复前发布会被服务端拒绝；请先重新解析或补充元数据。"))
    );
  }
  if (action === "reject" && asset.review_comment) {
    extra.push(/* @__PURE__ */ h(Notice, { tone: "info", key: "prev" }, "上次审核意见：", asset.review_comment));
  }
  return /* @__PURE__ */ h(
    Modal,
    {
      open: !!action,
      title: `${meta.title} · ${asset.title || asset.asset_key || ""}`,
      subtitle: `当前状态：${asset.status_label || KA_STATUS[asset.status] && KA_STATUS[asset.status].label || asset.status} · 版本 v${asset.version_no || 1}`,
      size: "wide",
      icon: meta.tone === "danger" ? "alert" : "shield",
      onClose: () => !busy && onClose(),
      footer: /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(Button, { onClick: onClose, disabled: busy }, "取消"), /* @__PURE__ */ h(Button, { variant: meta.tone, icon: action === "reject" || action === "retire" ? "xCircle" : "check", loading: busy, disabled: busy || action === "publish" && (asset.publish_blockers || []).length > 0, onClick: submit }, meta.label))
    },
    /* @__PURE__ */ h("div", { className: "xs-stack xs-stack--sm" }, /* @__PURE__ */ h(Notice, { tone: meta.tone === "danger" ? "warning" : "info" }, meta.hint), extra, !meta.noInput ? /* @__PURE__ */ h(Field, { label: meta.bodyKey === "reason" ? "原因（必填）" : "审核意见（可选）", htmlFor: "xs-ka-action-text", required: meta.required, error: error && error._local ? error.message : "" }, /* @__PURE__ */ h(Textarea, { id: "xs-ka-action-text", rows: 4, value: text, onChange: (e) => {
      setText(e.target.value);
      setError(null);
    }, placeholder: meta.placeholder, autoFocus: true, "data-autofocus": "true" })) : null, action === "retry-sync" && asset.sync_status ? /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "当前同步状态：", SYNC_LABELS[asset.sync_status] || asset.sync_status, "（", asset.sync_status_label || asset.sync_status, "）", asset.weknora_doc_id ? ` · WeKnora 文档 ${asset.weknora_doc_id}` : "") : null, error && !error._local ? /* @__PURE__ */ h(Notice, { tone: "danger", title: "操作失败" }, errorText(error), errorMeta(error) ? /* @__PURE__ */ h("div", { className: "xs-small xs-mono" }, errorMeta(error)) : null) : null)
  );
}
function AssetDetailDrawer({ assetId, ctx, onClose, open, onChanged, onAction }) {
  const res = useResource(() => assetId ? api.knowledgeAsset(assetId) : Promise.resolve(null), [assetId, ctx.pageNonce]);
  const a = res.data || null;
  const aa = a && a.allowed_actions || {};
  const actBtn = (action, label, opts = {}) => /* @__PURE__ */ h(Button, { size: "sm", variant: opts.variant || "secondary", icon: opts.icon, onClick: () => onAction(action, a) }, label);
  const canAny = a && (aa.approve || aa.reject || aa.publish || aa.retire || aa.rollback || aa.retry_sync || aa.reparse);
  return /* @__PURE__ */ h(
    Drawer,
    {
      open,
      title: a ? a.title || a.asset_key || "文档详情" : "文档详情",
      subtitle: a ? `${ASSET_TYPE_LABELS[a.asset_type] || a.asset_type_label || a.asset_type || ""} · v${a.version_no || 1} · ${a.asset_key || ""}` : "",
      size: "lg",
      icon: "file",
      onClose,
      footer: a ? /* @__PURE__ */ h(Fragment, null, aa.approve ? actBtn("approve", "通过审核", { variant: "primary", icon: "check" }) : null, aa.reject ? actBtn("reject", "驳回", { variant: "danger-ghost", icon: "xCircle" }) : null, aa.publish ? actBtn("publish", "发布", { variant: "primary", icon: "upload" }) : null, aa.retire ? actBtn("retire", "退役", { variant: "danger-ghost", icon: "archive" }) : null, aa.rollback ? actBtn("rollback", "回滚到此版本", { variant: "danger-ghost", icon: "refresh" }) : null, aa.retry_sync ? actBtn("retry-sync", "重试同步", { icon: "refresh" }) : null, aa.reparse ? actBtn("reparse", "重新解析", { icon: "refresh" }) : null, /* @__PURE__ */ h(Button, { size: "sm", icon: "refresh", onClick: res.reload }, "刷新"), /* @__PURE__ */ h(Button, { size: "sm", onClick: onClose }, "关闭")) : /* @__PURE__ */ h(Button, { onClick: onClose }, "关闭")
    },
    res.loading && !a ? /* @__PURE__ */ h(LoadingBlock, { label: "正在加载文档详情", rows: 5 }) : res.error && !a ? /* @__PURE__ */ h(ErrorState, { error: res.error, title: "文档详情加载失败", onRetry: res.reload }) : a ? /* @__PURE__ */ h("div", { className: "xs-stack xs-stack--sm" }, !canAny ? /* @__PURE__ */ h(Notice, { tone: "neutral", title: "当前账号/状态下没有可执行的审核或发布操作" }, "可查看元数据、片段与版本历史；", a.status === "published" ? "已发布内容仅审核/发布角色可退役或回滚。" : "审核/发布/退役需要对应角色权限，或当前状态不允许该操作。") : null, a.is_high_risk ? /* @__PURE__ */ h(Notice, { tone: "warning", title: "高风险内容" }, "受控/机密或特定类型（配方/专利/法规）属于高风险；审核人不能是上传人，发布需通过双人审核门禁。") : null, a.status === "published" && a.valid_to && new Date(a.valid_to) < /* @__PURE__ */ new Date() ? /* @__PURE__ */ h(Notice, { tone: "warning", title: "已过期" }, "该已发布文档已过期，不再参与默认检索；请更新到新版本或退役。") : null, /* @__PURE__ */ h("div", { className: "xs-row" }, /* @__PURE__ */ h(StatusBadge, { map: KA_STATUS, status: a.status, fallback: a.status_label }), /* @__PURE__ */ h(Badge, { tone: CLASS_TONE[a.classification] || "neutral" }, a.classification_label || CLASSIFICATIONS[a.classification] || a.classification), /* @__PURE__ */ h(Badge, { tone: SYNC_TONE[a.sync_status] || "neutral" }, a.sync_status_label || SYNC_LABELS[a.sync_status] || a.sync_status || "仅本地"), a.is_effective ? /* @__PURE__ */ h(Badge, { tone: "success" }, "有效可检索") : /* @__PURE__ */ h(Badge, { tone: "neutral" }, "当前不可检索"), a.is_demo ? /* @__PURE__ */ h(Badge, { tone: "warning" }, "演示数据") : null, (a.tags || []).map((t) => /* @__PURE__ */ h("span", { className: "xs-tag", key: t }, t))), a.parse_error ? /* @__PURE__ */ h(Notice, { tone: "danger", title: "解析失败/错误" }, a.parse_error, "。可点击“重新解析”重试；解析失败的内容不能发布。") : null, (a.parse_warnings || a.warnings || []).length ? /* @__PURE__ */ h(Notice, { tone: "warning", title: "解析警告" }, (a.parse_warnings || a.warnings).join("；")) : null, (a.publish_blockers || []).length ? /* @__PURE__ */ h(Notice, { tone: "warning", title: "发布阻断项" }, /* @__PURE__ */ h("ul", { className: "xs-small" }, (a.publish_blockers || []).map((b, i) => /* @__PURE__ */ h("li", { key: i }, "· ", b.field || "字段", "：", b.reason || b.message || "校验未通过")))) : null, a.review_comment ? /* @__PURE__ */ h(Notice, { tone: "info", title: "最近审核意见" }, a.review_comment, a.reviewed_by_name ? ` · ${a.reviewed_by_name}` : "", a.reviewed_at ? ` · ${fmtDateTime(a.reviewed_at)}` : "") : null, /* @__PURE__ */ h(Card, { title: "元数据", titleClassName: "", pad: true }, /* @__PURE__ */ h(
      DetailList,
      {
        columns: 2,
        items: [
          { label: "标题", value: a.title },
          { label: "资产编号", value: /* @__PURE__ */ h("span", { className: "xs-mono" }, a.asset_key || "—") },
          { label: "类型", value: a.asset_type_label || ASSET_TYPE_LABELS[a.asset_type] || a.asset_type },
          { label: "当前版本", value: `v${a.version_no || 1}` },
          { label: "密级", value: a.classification_label || CLASSIFICATIONS[a.classification] || a.classification },
          { label: "许可", value: a.license || "—" },
          { label: "来源 URL", value: a.source_url && /^https?:\/\//i.test(String(a.source_url)) ? /* @__PURE__ */ h("a", { href: a.source_url, target: "_blank", rel: "noopener noreferrer" }, a.source_url, " ", /* @__PURE__ */ h(Icon, { name: "external", size: 11 })) : a.source_url || "—", wide: true },
          { label: "生效日期", value: a.valid_from || "—" },
          { label: "失效日期", value: a.valid_to || "—" },
          { label: "上传人", value: a.uploaded_by_name || "—" },
          { label: "上传时间", value: fmtDateTime(a.created_at) },
          { label: "关联产品", value: a.product_name || a.product_id || "—" },
          { label: "原件", value: `${a.original_filename || "—"}${a.size ? ` · ${fmtBytes(a.size)}` : ""}`, wide: true },
          { label: "内容哈希", value: /* @__PURE__ */ h("span", { className: "xs-mono" }, a.content_hash || "—"), wide: true },
          { label: "发布人 / 时间", value: `${a.published_by_name || "—"}${a.published_at ? ` · ${fmtDateTime(a.published_at)}` : ""}` },
          { label: "最近更新", value: fmtDateTime(a.updated_at) }
        ]
      }
    )), /* @__PURE__ */ h(Card, { title: "WeKnora 映射与同步" }, /* @__PURE__ */ h(
      DetailList,
      {
        columns: 2,
        items: [
          { label: "同步状态", value: /* @__PURE__ */ h(Badge, { tone: SYNC_TONE[a.sync_status] || "neutral" }, a.sync_status_label || SYNC_LABELS[a.sync_status] || a.sync_status || "仅本地") },
          { label: "WeKnora 文档 ID", value: a.weknora_doc_id || "—" },
          { label: "WeKnora KB", value: a.weknora_kb_id || "—" },
          { label: "最近索引时间", value: a.indexed_at ? fmtDateTime(a.indexed_at) : "—" }
        ]
      }
    ), /* @__PURE__ */ h("div", { className: "xs-small xs-muted", style: { marginTop: 8 } }, "WeKnora 未配置或不可用时，检索会显式降级为本地已发布证据；同步失败不会被记为已索引，可重试。")), /* @__PURE__ */ h(Card, { title: `版本时间线（${(a.versions || []).length}）`, subtitle: "发布生成不可变版本；旧版本保留供已封存报告引用" }, (a.versions || []).length ? /* @__PURE__ */ h("ol", { className: "xs-timeline" }, (a.versions || []).map((v) => /* @__PURE__ */ h("li", { key: v.id, className: `xs-timeline__item ${v.id === a.id ? "xs-timeline__item--active" : ""}` }, /* @__PURE__ */ h("div", { className: "xs-timeline__head" }, /* @__PURE__ */ h("div", { className: "xs-timeline__title" }, /* @__PURE__ */ h("span", { className: "xs-mono" }, "v", v.version_no), /* @__PURE__ */ h(StatusBadge, { map: KA_STATUS, status: v.status, fallback: v.status_label }), v.is_current ? /* @__PURE__ */ h(Badge, { tone: "success" }, "当前有效") : null, v.id === a.id ? /* @__PURE__ */ h(Badge, { tone: "accent" }, "当前查看") : null), /* @__PURE__ */ h("span", { className: "xs-timeline__time" }, fmtDateTime(v.published_at || v.created_at))), /* @__PURE__ */ h("div", { className: "xs-timeline__meta" }, /* @__PURE__ */ h("span", null, v.title), v.uploaded_by_name ? /* @__PURE__ */ h("span", null, "上传人 ", v.uploaded_by_name) : null, v.valid_to ? /* @__PURE__ */ h("span", null, "有效期至 ", v.valid_to) : null, v.content_hash ? /* @__PURE__ */ h("span", { className: "xs-mono" }, "hash ", String(v.content_hash).slice(0, 12), "…") : null)))) : /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "暂无版本历史")), /* @__PURE__ */ h(Card, { title: `审核记录（${(a.approvals || []).length}）` }, (a.approvals || []).length ? /* @__PURE__ */ h("ol", { className: "xs-timeline" }, (a.approvals || []).map((ap) => /* @__PURE__ */ h("li", { key: ap.id, className: "xs-timeline__item" }, /* @__PURE__ */ h("div", { className: "xs-timeline__head" }, /* @__PURE__ */ h("div", { className: "xs-timeline__title" }, ap.gate, " · ", ap.decision === "approved" ? "通过" : ap.decision === "rejected" ? "驳回" : ap.decision, " · ", ap.actor_name || ap.actor_role || "—"), /* @__PURE__ */ h("span", { className: "xs-timeline__time" }, fmtDateTime(ap.created_at))), ap.comment ? /* @__PURE__ */ h("div", { className: "xs-timeline__body" }, ap.comment) : null))) : /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "尚无审核记录；上传后需审核通过并发布。")), /* @__PURE__ */ h(Card, { title: `检索片段（${(a.chunks || []).length}）`, subtitle: "发布后可被检索；定位（locator）用于证据引用" }, (a.chunks || []).length ? /* @__PURE__ */ h("div", { style: { maxHeight: 420, overflowY: "auto" } }, (a.chunks || []).map((c) => /* @__PURE__ */ h("div", { className: "xs-chunk", key: c.id || c.chunk_no }, /* @__PURE__ */ h("div", { className: "xs-chunk__meta" }, /* @__PURE__ */ h("span", null, "#", c.chunk_no), /* @__PURE__ */ h("span", null, "locator：", c.locator || "—"), c.content_hash ? /* @__PURE__ */ h("span", null, "hash ", String(c.content_hash).slice(0, 10), "…") : null), /* @__PURE__ */ h("div", { className: "xs-chunk__text" }, c.text)))) : /* @__PURE__ */ h(EmptyState2, { icon: "file", title: "暂无可检索片段", description: "解析失败或尚未解析；可点击“重新解析”。缺失片段会阻止发布。", compact: true }))) : null
  );
}
function SearchDebug({ ctx, overview }) {
  const [q, setQ] = (0, import_react10.useState)("");
  const [topK, setTopK] = (0, import_react10.useState)(5);
  const [busy, setBusy] = (0, import_react10.useState)(false);
  const [error, setError] = (0, import_react10.useState)(null);
  const [res, setRes] = (0, import_react10.useState)(null);
  const run = async (e) => {
    if (e) e.preventDefault();
    if (!q.trim() || busy) return;
    setBusy(true);
    setError(null);
    try {
      const data = await api.knowledgeSearch({ q: q.trim(), top_k: topK });
      setRes(data || {});
    } catch (e2) {
      setError(e2);
      setRes(null);
    } finally {
      setBusy(false);
    }
  };
  const wk = overview && overview.weknora || {};
  const wkKnown = !!(overview && (overview.weknora || overview.connection));
  return /* @__PURE__ */ h(
    Card,
    {
      title: "检索调试（只读）",
      subtitle: "仅检索已发布、有效且当前账号有权访问的片段；不写任何数据（除检索审计日志）",
      actions: wkKnown ? /* @__PURE__ */ h(Badge, { tone: wk.degraded ? "warning" : "success" }, wk.degraded ? "WeKnora 降级 · 本地证据" : "WeKnora 正常") : /* @__PURE__ */ h(Badge, { tone: "neutral" }, "正在检查连接状态…")
    },
    wkKnown && (wk.degraded || !wk.configured) ? /* @__PURE__ */ h("div", { style: { marginBottom: 10 } }, /* @__PURE__ */ h(Notice, { tone: "warning", title: "WeKnora 未配置/不可用" }, wk.message || "未配置 WeKnora：使用本地已发布证据检索，结果会显式标注降级与原因；不会把未发布草稿当作正式答案。")) : null,
    /* @__PURE__ */ h("form", { className: "xs-row xs-row--nowrap", onSubmit: run, role: "search", "aria-label": "知识检索调试", style: { alignItems: "flex-end", flexWrap: "wrap" } }, /* @__PURE__ */ h("div", { className: "xs-grow", style: { minWidth: 200 } }, /* @__PURE__ */ h("label", { className: "xs-field__label", htmlFor: "xs-kb-search-q" }, "查询"), /* @__PURE__ */ h(Input, { id: "xs-kb-search-q", value: q, onChange: (e) => setQ(e.target.value), placeholder: "例如：PA66-GF30 UL 94 V-0 1.5mm 拉伸强度" })), /* @__PURE__ */ h("div", null, /* @__PURE__ */ h("label", { className: "xs-field__label", htmlFor: "xs-kb-search-k" }, "Top-K"), /* @__PURE__ */ h(Select, { id: "xs-kb-search-k", value: String(topK), onChange: (e) => setTopK(Number(e.target.value)), style: { width: 90 } }, [3, 5, 8, 10, 20].map((n) => /* @__PURE__ */ h("option", { key: n, value: n }, n)))), /* @__PURE__ */ h(Button, { variant: "primary", type: "submit", icon: "search", loading: busy, disabled: busy || !q.trim() }, "检索")),
    error ? /* @__PURE__ */ h("div", { style: { marginTop: 12 } }, /* @__PURE__ */ h(ErrorState, { error, title: "检索失败", compact: true, onRetry: run })) : null,
    res ? /* @__PURE__ */ h("div", { style: { marginTop: 12 }, "aria-live": "polite" }, /* @__PURE__ */ h("div", { className: "xs-row", style: { marginBottom: 8 } }, /* @__PURE__ */ h(Badge, { tone: res.degraded ? "warning" : "success" }, "引擎 ", res.engine || "—"), res.degraded ? /* @__PURE__ */ h(Badge, { tone: "warning" }, "降级") : /* @__PURE__ */ h(Badge, { tone: "success" }, "正常"), /* @__PURE__ */ h("span", { className: "xs-small xs-muted" }, "命中 ", res.results ? res.results.length : 0, " 条 · 耗时 ", res.took_ms !== void 0 ? `${res.took_ms} ms` : "—", " · 可检索资产 ", res.allowed_asset_count ?? "—")), res.degraded || res.reason ? /* @__PURE__ */ h("div", { style: { marginBottom: 8 } }, /* @__PURE__ */ h(Notice, { tone: res.degraded ? "warning" : "info", title: res.degraded ? "降级说明" : "检索说明" }, res.reason || res.notice || "—")) : null, res.notice ? /* @__PURE__ */ h("div", { className: "xs-small xs-muted", style: { marginBottom: 8 } }, res.notice) : null, res.results && res.results.length ? res.results.map((r, i) => /* @__PURE__ */ h("div", { className: "xs-search-result", key: `${r.asset_id}-${i}` }, /* @__PURE__ */ h("div", { className: "xs-search-result__head" }, /* @__PURE__ */ h("div", null, /* @__PURE__ */ h("div", { className: "xs-strong" }, r.asset_id && ctx.can("knowledge.read") ? /* @__PURE__ */ h(
      "button",
      {
        type: "button",
        className: "xs-btn xs-btn--link",
        onClick: () => {
          const ev = new CustomEvent("xs-open-asset", { detail: r.asset_id });
          window.dispatchEvent(ev);
        }
      },
      r.title || r.asset_key || "资产"
    ) : r.title || "资产"), /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, r.asset_type_label || ASSET_TYPE_LABELS[r.asset_type] || r.asset_type, " · 版本 v", r.version_no ?? "—", " · ", CLASSIFICATIONS[r.classification] || r.classification || "", r.locator ? ` · 定位 ${r.locator}` : "", r.source ? ` · 来源 ${r.source}` : "")), /* @__PURE__ */ h("span", { className: "xs-search-result__score" }, "score ", typeof r.score === "number" ? r.score.toFixed(3) : r.score)), /* @__PURE__ */ h("div", { className: "xs-evidence__quote", style: { marginTop: 8 } }, String(r.quote || r.text || "").slice(0, 600), String(r.quote || r.text || "").length > 600 ? "…" : ""))) : /* @__PURE__ */ h(EmptyState2, { icon: "search", title: "未检索到匹配片段", description: "可能是未发布、过期、无权限或没有匹配内容；请调整查询词或确认知识库状态。系统不会伪造引用。", compact: true })) : null
  );
}
function EvalTab({ ctx, overview }) {
  const res = useResource(() => api.knowledgeEval(), [ctx.pageNonce]);
  const [running, setRunning] = (0, import_react10.useState)(false);
  const [error, setError] = (0, import_react10.useState)(null);
  const data = res.data || {};
  const latest = data.latest || null;
  const runs = data.runs || [];
  const cases = data.cases || [];
  const thresholds = data.thresholds || {};
  const canRun = ctx.can("knowledge.write");
  const wk = overview && overview.weknora || {};
  const wkKnown = !!(overview && (overview.weknora || overview.connection));
  const run = async () => {
    if (running) return;
    setRunning(true);
    setError(null);
    try {
      await api.knowledgeEvalRun();
      ctx.toast("success", "召回评测已运行，结果已保存");
      res.reload();
    } catch (e) {
      setError(e);
      ctx.toast("error", `评测失败：${errorText(e)}`, { error: e });
    } finally {
      setRunning(false);
    }
  };
  const pct = (v) => v === null || v === void 0 ? "—" : `${(Number(v) * 100).toFixed(1)}%`;
  const metricCards = latest ? [
    { key: "recall_at_5", label: "Recall@5", value: pct(latest.recall_at_5), threshold: `≥ ${pct(thresholds.recall_at_5)}`, pass: latest.passed && latest.passed.recall_at_5 },
    { key: "citation_accuracy", label: "引用定位准确率", value: pct(latest.citation_accuracy), threshold: `≥ ${pct(thresholds.citation_accuracy)}`, pass: latest.passed && latest.passed.citation_accuracy },
    { key: "p95_latency_ms", label: "P95 延迟", value: latest.p95_latency_ms !== void 0 && latest.p95_latency_ms !== null ? `${Math.round(latest.p95_latency_ms)} ms` : "—", threshold: `≤ ${thresholds.p95_latency_ms !== void 0 ? Math.round(thresholds.p95_latency_ms) : "—"} ms`, pass: latest.passed && latest.passed.p95_latency_ms },
    { key: "cases", label: "评测用例数", value: String(latest.total_cases ?? data.total_cases ?? 0), threshold: "演示建议 ≥ 30 条", pass: (latest.total_cases ?? 0) >= 30, neutral: true }
  ] : [];
  return /* @__PURE__ */ h("div", { className: "xs-stack" }, /* @__PURE__ */ h(
    Card,
    {
      title: "召回评测",
      subtitle: "在已发布且当前账号可见的知识上运行；指标用于质量门禁记录，不阻塞结构化匹配。",
      actions: /* @__PURE__ */ h(Button, { variant: "primary", icon: "play", loading: running, disabled: running || !canRun, onClick: run, title: !canRun ? "需要知识库写权限" : "" }, running ? "运行中…" : "运行评测")
    },
    !canRun ? /* @__PURE__ */ h("div", { style: { marginBottom: 10 } }, /* @__PURE__ */ h(Notice, { tone: "neutral" }, "当前角色无运行评测权限（需要 knowledge.write）；可查看历史结果与用例。")) : null,
    wkKnown && (wk.degraded || !wk.configured) ? /* @__PURE__ */ h("div", { style: { marginBottom: 10 } }, /* @__PURE__ */ h(Notice, { tone: "warning", title: "当前为本地证据 / WeKnora 降级" }, wk.message || "WeKnora 未配置或不可用：评测在本地已发布索引上运行，结果代表本地基线，不代表外部检索质量。")) : null,
    error && !error._local ? /* @__PURE__ */ h(ErrorState, { error, title: "评测运行失败", compact: true, onRetry: run }) : null,
    res.loading && !res.data ? /* @__PURE__ */ h(LoadingBlock, { label: "正在加载评测结果", rows: 3 }) : res.error && !res.data ? /* @__PURE__ */ h(ErrorState, { error: res.error, title: "评测数据加载失败", onRetry: res.reload }) : !latest ? /* @__PURE__ */ h(
      EmptyState2,
      {
        icon: "chart",
        title: "尚未运行召回评测",
        description: `评测集共有 ${cases.length} 条问题。运行后会计算 Recall@5、引用定位准确率、P95 延迟与无答案拒答率，并保存历史。`,
        action: canRun ? /* @__PURE__ */ h(Button, { variant: "primary", icon: "play", loading: running, onClick: run }, "运行评测") : null,
        compact: true
      }
    ) : /* @__PURE__ */ h("div", { className: "xs-stack xs-stack--sm" }, /* @__PURE__ */ h("div", { className: "xs-row" }, /* @__PURE__ */ h(Badge, { tone: latest.overall_passed ? "success" : "danger", icon: latest.overall_passed ? "check" : "alert" }, latest.overall_passed ? "本次评测达标" : "本次评测未全部达标"), /* @__PURE__ */ h("span", { className: "xs-small xs-muted" }, "最近运行 ", fmtDateTime(latest.created_at), " · 用例 ", latest.total_cases, " 条", latest.case_count_warning ? "（少于 30 条，建议补充）" : "")), data.case_count_warning ? /* @__PURE__ */ h(Notice, { tone: "warning" }, data.case_count_warning) : null, /* @__PURE__ */ h("div", { className: "xs-stat-row", style: { marginBottom: 0 } }, metricCards.map((m) => /* @__PURE__ */ h("div", { className: "xs-stat", key: m.key }, /* @__PURE__ */ h("div", { className: "xs-stat__label" }, m.label), /* @__PURE__ */ h("div", { className: "xs-stat__value", style: { fontSize: 22, lineHeight: "30px" } }, m.value), /* @__PURE__ */ h("div", { className: "xs-row xs-row--tight", style: { marginTop: 4 } }, /* @__PURE__ */ h(Badge, { tone: m.neutral ? m.pass ? "success" : "warning" : m.pass ? "success" : "danger" }, m.neutral ? m.pass ? "充足" : "偏少" : m.pass ? "达标" : "未达标"), /* @__PURE__ */ h("span", { className: "xs-small xs-muted" }, "阈值 ", m.threshold))))), latest.no_answer_rate !== void 0 && latest.no_answer_rate !== null ? /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "无答案拒答率：", pct(latest.no_answer_rate), "（无答案问题应如实拒答，不编造引用）。") : null, (latest.blocking_issues || []).length ? /* @__PURE__ */ h(Notice, { tone: "warning", title: "阻塞问题" }, /* @__PURE__ */ h("ul", { className: "xs-small" }, latest.blocking_issues.map((b, i) => /* @__PURE__ */ h("li", { key: i }, "· ", typeof b === "string" ? b : b.message || b.reason || JSON.stringify(b))))) : null, (latest.missed_case_ids || []).length || (latest.citation_missed_case_ids || []).length ? /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "未命中用例：", (latest.missed_case_ids || []).join("、") || "无", "；定位不一致用例：", (latest.citation_missed_case_ids || []).join("、") || "无", "。") : null)
  ), runs.length > 1 ? /* @__PURE__ */ h(Card, { title: "评测历史", subtitle: "最近 20 次运行；旧结果保留，不覆盖。" }, /* @__PURE__ */ h(TableWrap, { label: "评测历史" }, /* @__PURE__ */ h("thead", null, /* @__PURE__ */ h("tr", null, /* @__PURE__ */ h(Th, null, "运行时间"), /* @__PURE__ */ h(Th, null, "用例数"), /* @__PURE__ */ h(Th, null, "Recall@5"), /* @__PURE__ */ h(Th, null, "引用定位准确率"), /* @__PURE__ */ h(Th, null, "P95 延迟"), /* @__PURE__ */ h(Th, null, "结论"))), /* @__PURE__ */ h("tbody", null, runs.map((r) => /* @__PURE__ */ h("tr", { key: r.id }, /* @__PURE__ */ h("td", null, fmtDateTime(r.created_at), /* @__PURE__ */ h("span", { className: "xs-small xs-muted" }, " · ", fmtRelative(r.created_at))), /* @__PURE__ */ h("td", { className: "xs-table__num" }, r.total_cases), /* @__PURE__ */ h("td", { className: "xs-table__num" }, pct(r.recall_at_5)), /* @__PURE__ */ h("td", { className: "xs-table__num" }, pct(r.citation_accuracy)), /* @__PURE__ */ h("td", { className: "xs-table__num" }, r.p95_latency_ms !== void 0 ? `${Math.round(r.p95_latency_ms)} ms` : "—"), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h(Badge, { tone: r.overall_passed ? "success" : "danger" }, r.overall_passed ? "达标" : "未达标"))))))) : null, /* @__PURE__ */ h(Card, { title: `评测集用例（${cases.length}）`, subtitle: "演示评测集覆盖 TDS 数值/条件、工艺窗口、阻燃/合规、专利/文献、无答案拒答；上线建议 ≥ 30 条经评审标注的问答对。" }, cases.length ? /* @__PURE__ */ h("div", { className: "xs-col xs-col--tight" }, cases.map((c) => /* @__PURE__ */ h("div", { className: "xs-annotation", key: c.id }, /* @__PURE__ */ h("div", { className: "xs-annotation__meta" }, (c.tags || []).map((t) => /* @__PURE__ */ h("span", { className: "xs-tag", key: t }, t)), c.is_demo ? /* @__PURE__ */ h(Badge, { tone: "warning" }, "演示用例") : null, /* @__PURE__ */ h("span", null, "期望资产 ", c.expected_asset_key || "—", c.expected_locator ? ` · 定位 ${c.expected_locator}` : "")), /* @__PURE__ */ h("div", { className: "xs-small", style: { overflowWrap: "anywhere" } }, c.question)))) : /* @__PURE__ */ h(EmptyState2, { icon: "help", title: "暂无评测用例", description: "评测集尚未初始化或当前账号不可见；请联系知识运营管理员。", compact: true })));
}
function KnowledgePage({ ctx }) {
  const defaults = (0, import_react10.useMemo)(
    () => ({ tab: "documents", q: "", type: "", status: "", classification: "", bucket: "all", review: "pending", page: 1, page_size: 20, upload: "", sync: "" }),
    []
  );
  const [query, setQuery] = useQueryParams(defaults, ctx.route, "/knowledge");
  const [qText, setQText] = (0, import_react10.useState)(query.q || "");
  const [uploadOpen, setUploadOpen] = (0, import_react10.useState)(false);
  const [detailId, setDetailId] = (0, import_react10.useState)("");
  const [action, setAction] = (0, import_react10.useState)(null);
  const [syncNotice, setSyncNotice] = (0, import_react10.useState)(false);
  const [reviewError, setReviewError] = (0, import_react10.useState)(null);
  const [quickBusy, setQuickBusy] = (0, import_react10.useState)("");
  const pageTab = ["documents", "review", "eval"].includes(query.tab) ? query.tab : "documents";
  const canUpload = ctx.can("knowledge.write");
  const canReview = ctx.can("knowledge.review");
  const canPublish = ctx.can("knowledge.publish");
  const canRetire = ctx.can("knowledge.retire");
  const overviewRes = useResource(() => api.knowledgeOverview(), [ctx.pageNonce]);
  (0, import_react10.useEffect)(() => {
    setQText(query.q || "");
  }, [query.q]);
  const wantUpload = ctx.route.query.upload === "1";
  const wantSync = ctx.route.query.sync === "1";
  (0, import_react10.useEffect)(() => {
    if (wantUpload) {
      if (ctx.can("knowledge.write")) setUploadOpen(true);
      else ctx.toast("warning", "当前角色无上传知识文档权限（需要 knowledge.write）");
      setQuery({ upload: "" }, { resetPage: false });
    }
  }, [wantUpload]);
  (0, import_react10.useEffect)(() => {
    if (wantSync) {
      setSyncNotice(true);
      setQuery({ sync: "", tab: "documents" }, { resetPage: false });
      window.setTimeout(() => {
        const el = document.getElementById("xs-sync-area");
        if (el && el.scrollIntoView) el.scrollIntoView({ block: "center" });
      }, 80);
    }
  }, [wantSync]);
  (0, import_react10.useEffect)(() => {
    const onOpen = (e) => {
      if (e && e.detail) setDetailId(String(e.detail));
    };
    window.addEventListener("xs-open-asset", onOpen);
    return () => window.removeEventListener("xs-open-asset", onOpen);
  }, []);
  const listParams = (0, import_react10.useMemo)(() => {
    const base = {
      q: query.q || void 0,
      asset_type: query.type || void 0,
      classification: query.classification || void 0,
      page: query.page,
      page_size: query.page_size
    };
    if (pageTab === "review") {
      if (query.review === "rejected") return { ...base, status: "rejected" };
      if (query.review === "approved") return { ...base, tab: "approved" };
      return { ...base, tab: "pending" };
    }
    return { ...base, tab: query.bucket && query.bucket !== "all" ? query.bucket : "all", status: query.status || void 0 };
  }, [pageTab, query.q, query.type, query.classification, query.status, query.bucket, query.review, query.page, query.page_size]);
  const listRes = useResource(() => pageTab === "eval" ? Promise.resolve({ items: [], total: 0 }) : api.knowledgeAssets(listParams), [pageTab, JSON.stringify(listParams), ctx.pageNonce]);
  const items = listOf(listRes.data);
  const total = totalOf(listRes.data, items);
  const listLoading = listRes.loading && !listRes.data;
  const reviewSub = query.review || "pending";
  (0, import_react10.useEffect)(() => {
    setReviewError(null);
  }, [pageTab, reviewSub]);
  const overview = overviewRes.data || {};
  const counts = overview.counts || {};
  const evalSummary = overview.eval_summary || {};
  const wk = overview.weknora || overview.connection || {};
  const wkKnown = !!(overview.weknora || overview.connection);
  const syncCounts = overview.sync_counts || {};
  const pendingCount = (counts.pending_review || 0) + (counts.extracted || 0);
  const switchTab = (tab) => {
    setQuery({ tab, page: 1, q: "", type: "", status: "", classification: "", bucket: "all", review: "pending" });
    setQText("");
  };
  const applySearch = () => setQuery({ q: qText.trim(), page: 1 });
  const resetFilters = () => {
    setQText("");
    setQuery({ q: "", type: "", status: "", classification: "", bucket: "all", review: "pending", page: 1 });
  };
  const hasFilters = !!(query.q || query.type || query.classification || pageTab === "documents" && query.status || pageTab === "documents" && query.bucket && query.bucket !== "all" || pageTab === "review" && query.review !== "pending");
  const onChanged = () => {
    listRes.reload();
    overviewRes.reload();
  };
  const onAction = (act, asset) => setAction({ action: act, asset });
  const quickAction = async (act, asset, comment) => {
    if (quickBusy) return;
    setReviewError(null);
    if ((act === "reject" || act === "retire" || act === "rollback") && !comment.trim()) {
      setReviewError({ _local: true, message: "请填写原因/意见" });
      return;
    }
    setQuickBusy(`${act}-${asset.id}`);
    try {
      const meta = ACTION_META[act];
      const body = meta.noInput ? {} : { [meta.bodyKey]: comment.trim() };
      await api.knowledgeAction(asset.id, act, body);
      ctx.toast("success", `操作成功：${meta.title}`);
      onChanged();
    } catch (e) {
      setReviewError(e);
      ctx.toast("error", `操作失败：${errorText(e)}`, { error: e });
    } finally {
      setQuickBusy("");
    }
  };
  const tableRows = (mode) => /* @__PURE__ */ h(Fragment, null, items.length ? /* @__PURE__ */ h(TableWrap, { label: mode === "review" ? "知识审核队列" : "知识文档列表" }, /* @__PURE__ */ h("thead", null, /* @__PURE__ */ h("tr", null, /* @__PURE__ */ h(Th, null, "标题 / 资产编号"), /* @__PURE__ */ h(Th, null, "类型 / 版本"), /* @__PURE__ */ h(Th, null, "状态"), /* @__PURE__ */ h(Th, null, "密级"), /* @__PURE__ */ h(Th, null, "同步"), /* @__PURE__ */ h(Th, null, "有效期"), /* @__PURE__ */ h(Th, null, "上传人"), /* @__PURE__ */ h(Th, null, "更新时间"), mode === "review" ? /* @__PURE__ */ h(Th, null, "审核操作") : null)), /* @__PURE__ */ h("tbody", null, items.map((a) => {
    const syncTone = SYNC_TONE[a.sync_status] || "neutral";
    const expired = a.status === "published" && a.valid_to && a.to && new Date(a.valid_to) < /* @__PURE__ */ new Date();
    return /* @__PURE__ */ h(
      "tr",
      {
        key: a.id,
        className: "xs-table__row--clickable",
        tabIndex: 0,
        onClick: () => setDetailId(a.id),
        onKeyDown: (e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            setDetailId(a.id);
          }
        },
        "aria-label": `查看文档 ${a.title || a.asset_key || ""}`
      },
      /* @__PURE__ */ h("td", { style: { minWidth: 220 } }, /* @__PURE__ */ h("div", { className: "xs-table__cell--strong" }, a.title || "（无标题）"), /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, /* @__PURE__ */ h("span", { className: "xs-mono" }, a.asset_key || "—"), a.product_name ? ` · ${a.product_name}` : "", a.is_high_risk ? /* @__PURE__ */ h(Badge, { tone: "warning" }, "高风险") : null)),
      /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("div", null, a.asset_type_label || ASSET_TYPE_LABELS[a.asset_type] || a.asset_type), /* @__PURE__ */ h("div", { className: "xs-small xs-muted xs-mono" }, "v", a.version_no ?? "—")),
      /* @__PURE__ */ h("td", null, /* @__PURE__ */ h(StatusBadge, { map: KA_STATUS, status: a.status, fallback: a.status_label }), expired ? /* @__PURE__ */ h("div", { className: "xs-small", style: { color: "var(--xs-color-warning)" } }, "已过期") : null, a.parse_error ? /* @__PURE__ */ h("div", { className: "xs-small", style: { color: "var(--xs-color-danger)" } }, "解析失败") : null),
      /* @__PURE__ */ h("td", null, /* @__PURE__ */ h(Badge, { tone: CLASS_TONE[a.classification] || "neutral" }, a.classification_label || CLASSIFICATIONS[a.classification] || a.classification || "—")),
      /* @__PURE__ */ h("td", null, /* @__PURE__ */ h(Badge, { tone: syncTone }, a.sync_status_label || SYNC_LABELS[a.sync_status] || a.sync_status || "仅本地")),
      /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("div", { className: "xs-small" }, a.valid_from || "—", " ~ ", a.valid_to || "长期")),
      /* @__PURE__ */ h("td", null, a.uploaded_by_name || "—"),
      /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("div", null, fmtRelative(a.updated_at || a.created_at)), /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, fmtDateTime(a.updated_at || a.created_at))),
      mode === "review" ? /* @__PURE__ */ h("td", { onClick: (e) => e.stopPropagation() }, /* @__PURE__ */ h("div", { className: "xs-inline-actions" }, canReview && ["pending_review", "extracted"].includes(a.status) ? /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(Button, { size: "sm", variant: "primary", icon: "check", loading: quickBusy === `approve-${a.id}`, onClick: () => quickAction("approve", a, "") }, "通过"), /* @__PURE__ */ h(Button, { size: "sm", variant: "danger-ghost", icon: "xCircle", loading: quickBusy === `reject-${a.id}`, onClick: () => onAction("reject", a) }, "驳回")) : null, canPublish && a.status === "approved" ? /* @__PURE__ */ h(Button, { size: "sm", variant: "primary", icon: "upload", loading: quickBusy === `publish-${a.id}`, onClick: () => quickAction("publish", a, "") }, "发布") : null, canRetire && a.status === "published" ? /* @__PURE__ */ h(Button, { size: "sm", variant: "danger-ghost", icon: "archive", loading: quickBusy === `retire-${a.id}`, onClick: () => onAction("retire", a) }, "退役") : null, !(canReview && ["pending_review", "extracted"].includes(a.status) || canPublish && a.status === "approved" || canRetire && a.status === "published") ? /* @__PURE__ */ h("span", { className: "xs-small xs-muted" }, "打开详情查看可用操作") : null)) : null
    );
  }))) : /* @__PURE__ */ h(
    EmptyState2,
    {
      icon: mode === "review" ? "shield" : "book",
      title: mode === "review" ? reviewSub === "rejected" ? "没有已驳回的文档" : reviewSub === "approved" ? "没有待发布的文档" : "审核队列为空" : "没有符合条件的文档",
      description: hasFilters ? "当前筛选条件没有匹配文档。可调整关键词/类型/密级，或清除筛选查看全部。" : mode === "review" ? "新的上传或新版本会进入审核队列；审核通过后仍需发布才参与正式检索。" : "上传第一份知识文档后，会解析为可检索片段；审核发布后用于方案证据。",
      action: hasFilters ? /* @__PURE__ */ h(Button, { variant: "primary", icon: "refresh", onClick: resetFilters }, "清除筛选") : canUpload ? /* @__PURE__ */ h(Button, { variant: "primary", icon: "upload", onClick: () => setUploadOpen(true) }, "上传知识文档") : null
    }
  ));
  return /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(
    PageHeader,
    {
      eyebrow: "知识库管理",
      title: "知识库",
      description: "管理 TDS、标准、专利、文献等知识资产：审核发布、版本与同步、召回评测与只读检索调试。WeKnora 未配置时显式降级为本地证据。",
      actions: /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(Button, { icon: "refresh", onClick: () => {
        overviewRes.reload();
        listRes.reload();
      } }, "刷新"), canUpload ? /* @__PURE__ */ h(Button, { variant: "primary", icon: "upload", onClick: () => setUploadOpen(true) }, "上传文档") : /* @__PURE__ */ h(Badge, { tone: "neutral", icon: "lock" }, "当前角色只读"))
    }
  ), /* @__PURE__ */ h("div", { className: "xs-stat-row" }, /* @__PURE__ */ h("div", { className: "xs-stat" }, /* @__PURE__ */ h("div", { className: "xs-stat__label" }, /* @__PURE__ */ h(Icon, { name: "checkCircle", size: 13 }), " 已发布"), /* @__PURE__ */ h("div", { className: "xs-stat__value" }, overviewRes.loading && !overviewRes.data ? /* @__PURE__ */ h(Skeleton, { width: 40, height: 28 }) : counts.published ?? "—"), /* @__PURE__ */ h("div", { className: "xs-stat__meta" }, "已通过审核并发布，参与正式检索")), /* @__PURE__ */ h("div", { className: "xs-stat" }, /* @__PURE__ */ h("div", { className: "xs-stat__label" }, /* @__PURE__ */ h(Icon, { name: "clock", size: 13 }), " 待审核 / 待校对"), /* @__PURE__ */ h("div", { className: "xs-stat__value" }, overviewRes.loading && !overviewRes.data ? /* @__PURE__ */ h(Skeleton, { width: 40, height: 28 }) : pendingCount), /* @__PURE__ */ h("div", { className: "xs-stat__meta" }, "含待审核、已抽取待校对、解析中")), /* @__PURE__ */ h("div", { className: "xs-stat" }, /* @__PURE__ */ h("div", { className: "xs-stat__label" }, /* @__PURE__ */ h(Icon, { name: "alert", size: 13 }), " 解析失败 / 过期"), /* @__PURE__ */ h("div", { className: "xs-stat__value" }, overviewRes.loading && !overviewRes.data ? /* @__PURE__ */ h(Skeleton, { width: 40, height: 28 }) : `${counts.failed || 0} / ${counts.expired || 0}`), /* @__PURE__ */ h("div", { className: "xs-stat__meta" }, "失败可重试解析；60 天内到期 ", overview.expiring_60d ?? 0, " 份")), /* @__PURE__ */ h("div", { className: "xs-stat" }, /* @__PURE__ */ h("div", { className: "xs-stat__label" }, /* @__PURE__ */ h(Icon, { name: "chart", size: 13 }), " 召回评测（Recall@5）"), /* @__PURE__ */ h("div", { className: "xs-stat__value", style: { fontSize: 22, lineHeight: "32px" } }, overviewRes.loading && !overviewRes.data ? /* @__PURE__ */ h(Skeleton, { width: 64, height: 28 }) : evalSummary.latest_recall_at_5 !== null && evalSummary.latest_recall_at_5 !== void 0 ? `${(Number(evalSummary.latest_recall_at_5) * 100).toFixed(1)}%` : "未运行"), /* @__PURE__ */ h("div", { className: "xs-stat__meta" }, evalSummary.overall_passed === true ? /* @__PURE__ */ h(Badge, { tone: "success" }, "达标") : evalSummary.overall_passed === false ? /* @__PURE__ */ h(Badge, { tone: "danger" }, "未达标") : null, " ", evalSummary.total_cases ? `用例 ${evalSummary.total_cases} 条` : "前往“召回评测”运行"))), overviewRes.error && !overviewRes.data ? /* @__PURE__ */ h("div", { style: { marginBottom: 12 } }, /* @__PURE__ */ h(ErrorState, { error: overviewRes.error, title: "知识库概览加载失败", compact: true, onRetry: overviewRes.reload })) : null, /* @__PURE__ */ h("div", { id: "xs-sync-area" }, /* @__PURE__ */ h(
    Notice,
    {
      tone: !wkKnown ? "neutral" : wk.degraded ? "warning" : "success",
      title: /* @__PURE__ */ h("span", { className: "xs-row xs-row--tight" }, "WeKnora 连接状态：", wkKnown ? /* @__PURE__ */ h(Badge, { tone: wk.degraded ? "warning" : "success" }, wk.status === "mock" ? "Mock 模式" : wk.degraded ? wk.configured ? "降级 / 连接异常" : "未配置" : "正常") : /* @__PURE__ */ h(Badge, { tone: "neutral" }, "正在读取状态…"), wk.mock ? /* @__PURE__ */ h("span", { className: "xs-tag" }, "离线契约适配器（未访问真实实例）") : null),
      action: /* @__PURE__ */ h("div", { className: "xs-row" }, /* @__PURE__ */ h(Button, { size: "sm", icon: "refresh", onClick: overviewRes.reload }, "刷新状态"), ctx.isAdmin ? /* @__PURE__ */ h("a", { className: "xs-btn xs-btn--ghost xs-btn--compact", href: "#/settings?tab=knowledge" }, "配置连接 ", /* @__PURE__ */ h(Icon, { name: "arrowRight", size: 13 })) : null)
    },
    /* @__PURE__ */ h("div", null, !wkKnown ? "正在读取知识库连接状态；读取完成前不判断是否降级。" : wk.message || (wk.degraded ? "当前使用本地已发布证据，显式降级。" : "WeKnora 已配置；详细连通性由管理员连接测试确认。")),
    /* @__PURE__ */ h("div", { className: "xs-small xs-muted", style: { marginTop: 4 } }, "同步计数：已同步 ", syncCounts.synced ?? 0, " · 待同步 ", syncCounts.pending ?? 0, " · 同步失败 ", syncCounts.failed ?? 0, " · 仅本地 ", syncCounts.local_only ?? 0, "。", syncNotice ? " 单文档同步：打开文档详情 → “重试同步”；失败不会记为已索引，也不会中断结构化匹配。" : "")
  )), /* @__PURE__ */ h("div", { style: { marginTop: 16 } }, /* @__PURE__ */ h(
    Tabs,
    {
      tabs: [
        { id: "documents", label: "文档库", icon: "book", count: overview.total ?? void 0 },
        { id: "review", label: "审核队列", icon: "shield", count: pendingCount || void 0 },
        { id: "eval", label: "召回评测", icon: "chart" }
      ],
      active: pageTab,
      onChange: switchTab,
      label: "知识库标签"
    }
  )), pageTab === "eval" ? /* @__PURE__ */ h(EvalTab, { ctx, overview }) : null, pageTab !== "eval" ? /* @__PURE__ */ h(Fragment, null, pageTab === "review" ? /* @__PURE__ */ h("div", { className: "xs-filter-pills", role: "group", "aria-label": "审核队列分组", style: { marginBottom: 12 } }, /* @__PURE__ */ h(Pill, { selected: reviewSub === "pending", onClick: () => setQuery({ review: "pending", page: 1 }) }, "待审核 / 待校对"), /* @__PURE__ */ h(Pill, { selected: reviewSub === "approved", onClick: () => setQuery({ review: "approved", page: 1 }) }, "已审核待发布"), /* @__PURE__ */ h(Pill, { selected: reviewSub === "rejected", onClick: () => setQuery({ review: "rejected", page: 1 }) }, "已驳回"), /* @__PURE__ */ h("span", { className: "xs-small xs-muted" }, "审核/发布需对应角色；高风险（受控/机密、配方/专利/法规）要求审核人 ≠ 上传人。")) : /* @__PURE__ */ h("div", { className: "xs-filter-pills", role: "group", "aria-label": "文档库快捷筛选", style: { marginBottom: 12 } }, [
    ["all", "全部"],
    ["published", "已发布"],
    ["pending", "待审核"],
    ["approved", "待发布"],
    ["expiring", "即将到期"],
    ["failed", "解析失败"],
    ["expired", "已过期"],
    ["retired", "已退役"]
  ].map(([v, l]) => /* @__PURE__ */ h(Pill, { key: v, selected: (query.bucket || "all") === v, onClick: () => setQuery({ bucket: v, page: 1 }) }, l, listRes.data && listRes.data.counts && listRes.data.counts[v] !== void 0 ? /* @__PURE__ */ h("span", { className: "xs-pill__count" }, listRes.data.counts[v]) : null))), /* @__PURE__ */ h("div", { className: "xs-filterbar", role: "search", "aria-label": "筛选知识文档" }, /* @__PURE__ */ h("div", { className: "xs-filterbar__item xs-filterbar__item--grow" }, /* @__PURE__ */ h("label", { htmlFor: "xs-k-q" }, "关键词"), /* @__PURE__ */ h(
    Input,
    {
      id: "xs-k-q",
      type: "search",
      placeholder: "标题 / 资产编号 / 标签 / 正文",
      value: qText,
      onChange: (e) => setQText(e.target.value),
      onKeyDown: (e) => {
        if (e.key === "Enter") {
          e.preventDefault();
          applySearch();
        }
      }
    }
  )), /* @__PURE__ */ h("div", { className: "xs-filterbar__item" }, /* @__PURE__ */ h("label", { htmlFor: "xs-k-type" }, "资料类型"), /* @__PURE__ */ h(Select, { id: "xs-k-type", value: query.type || "", onChange: (e) => setQuery({ type: e.target.value, page: 1 }) }, /* @__PURE__ */ h("option", { value: "" }, "全部类型"), Object.keys(ASSET_TYPES_MAP).map((k) => /* @__PURE__ */ h("option", { key: k, value: k }, ASSET_TYPES_MAP[k])))), /* @__PURE__ */ h("div", { className: "xs-filterbar__item" }, /* @__PURE__ */ h("label", { htmlFor: "xs-k-class" }, "密级"), /* @__PURE__ */ h(Select, { id: "xs-k-class", value: query.classification || "", onChange: (e) => setQuery({ classification: e.target.value, page: 1 }) }, /* @__PURE__ */ h("option", { value: "" }, "全部密级"), Object.keys(CLASSIFICATIONS).map((k) => /* @__PURE__ */ h("option", { key: k, value: k }, CLASSIFICATIONS[k])))), pageTab === "documents" ? /* @__PURE__ */ h("div", { className: "xs-filterbar__item" }, /* @__PURE__ */ h("label", { htmlFor: "xs-k-status" }, "状态"), /* @__PURE__ */ h(Select, { id: "xs-k-status", value: query.status || "", onChange: (e) => setQuery({ status: e.target.value, page: 1 }) }, /* @__PURE__ */ h("option", { value: "" }, "全部状态"), Object.keys(KA_STATUS).map((k) => /* @__PURE__ */ h("option", { key: k, value: k }, KA_STATUS[k].label)))) : null, /* @__PURE__ */ h("div", { className: "xs-filterbar__actions" }, /* @__PURE__ */ h(Button, { variant: "primary", icon: "search", onClick: applySearch }, "查询"), /* @__PURE__ */ h(Button, { icon: "refresh", onClick: resetFilters, disabled: !hasFilters }, "清除筛选"))), reviewError && reviewError._local ? /* @__PURE__ */ h("div", { style: { marginBottom: 10 } }, /* @__PURE__ */ h(Notice, { tone: "warning" }, reviewError.message)) : null, reviewError && !reviewError._local ? /* @__PURE__ */ h("div", { style: { marginBottom: 10 } }, /* @__PURE__ */ h(ErrorState, { error: reviewError, title: "审核操作失败", compact: true, onRetry: () => setReviewError(null) })) : null, listRes.error && !listRes.data ? /* @__PURE__ */ h(ErrorState, { error: listRes.error, title: "知识文档列表加载失败", onRetry: listRes.reload }) : listLoading ? /* @__PURE__ */ h(Card, null, /* @__PURE__ */ h(LoadingBlock, { label: "正在加载知识文档", rows: 5 })) : /* @__PURE__ */ h("div", null, /* @__PURE__ */ h("div", { className: "xs-row xs-row--between", style: { marginBottom: 8 } }, /* @__PURE__ */ h("span", { className: "xs-filter-count" }, "共 ", total, " 份文档", pageTab === "review" ? ` · ${reviewSub === "pending" ? "待审核/待校对" : reviewSub === "approved" ? "已审核待发布" : "已驳回"}` : "", " · 第 ", query.page, " / ", Math.max(1, Math.ceil(total / Number(query.page_size || 20))), " 页"), listRes.loading ? /* @__PURE__ */ h("span", { className: "xs-row xs-row--tight xs-small xs-muted", role: "status" }, /* @__PURE__ */ h(Skeleton, { width: 56, height: 10 }), " 更新中…") : null), tableRows(pageTab), items.length ? /* @__PURE__ */ h(
    Pagination,
    {
      page: Number(query.page) || 1,
      pageSize: Number(query.page_size) || 20,
      total,
      onChange: (p) => setQuery({ page: p }, { resetPage: false }),
      onPageSize: (s) => setQuery({ page_size: s, page: 1 }),
      label: "知识文档分页"
    }
  ) : null), pageTab === "documents" ? /* @__PURE__ */ h("div", { style: { marginTop: 24 } }, /* @__PURE__ */ h(SearchDebug, { ctx, overview })) : null) : null, /* @__PURE__ */ h(
    UploadModal,
    {
      open: uploadOpen,
      ctx,
      onClose: () => setUploadOpen(false),
      onDone: (res, openDetail) => {
        overviewRes.reload();
        listRes.reload();
        if (openDetail && res && res.id) setDetailId(res.id);
      }
    }
  ), /* @__PURE__ */ h(
    AssetDetailDrawer,
    {
      assetId: detailId,
      open: !!detailId,
      ctx,
      onClose: () => setDetailId(""),
      onChanged,
      onAction: (act, asset) => {
        if (act === "retry-sync" || act === "reparse") setAction({ action: act, asset });
        else if (act === "rollback") setAction({ action: "rollback", asset, detail: true });
        else setAction({ action: act, asset });
      }
    }
  ), /* @__PURE__ */ h(
    ActionModal,
    {
      action: action ? action.action : "",
      asset: action ? action.asset : null,
      ctx,
      onClose: () => setAction(null),
      onDone: (act, res) => {
        setAction(null);
        overviewRes.reload();
        listRes.reload();
        if (action && action.detail && action.asset) {
          setDetailId("");
          window.setTimeout(() => setDetailId(action.asset.id), 30);
        }
        if (act === "reparse" || act === "retry-sync") {
          if (action && action.asset) {
            setDetailId("");
            window.setTimeout(() => setDetailId(action.asset.id), 30);
          }
        }
      }
    }
  ));
}

// plugins/xiaosu-workbench/client/src/pages/MasterDataPage.jsx
var import_react13 = require("react");

// plugins/xiaosu-workbench/client/src/ImportWizard.jsx
var import_react11 = require("react");
var STEPS = ["选择类型与文件", "预检与列映射", "提交与进度/回执"];
var DEDUPE_OPTIONS = [
  ["skip", "跳过重复", "同键同值跳过；同键异值进入待人工确认（默认）"],
  ["overwrite_draft", "覆盖草稿", "仅覆盖草稿/待审记录；已发布版本永不覆盖"],
  ["new_version", "创建新版本", "同键异值创建新版本/待审，不覆盖旧有效版本"],
  ["manual", "冲突人工确认", "所有冲突行暂存待人工确认，不自动写入"]
];
var MODE_OPTIONS = [
  ["auto", "自动（推荐）", "行数与大小均不超过阈值时同步执行，否则自动转为后台异步任务"],
  ["sync", "同步执行", "立即返回回执；超过阈值时服务端会拒绝或转异步"],
  ["async", "后台异步", "创建后台任务并返回任务 ID，可离开页面后按任务 ID 恢复"]
];
var POLL_STATUS = ["queued", "running", "paused"];
var ACCEPT2 = ".csv,.xlsx,.xls";
function jobStatus(job) {
  return job && job.status ? job.status : "";
}
function statsOf(job) {
  const j = job || {};
  const s = j.stats || {};
  return {
    total: s.total ?? j.row_count ?? 0,
    processed: s.processed ?? j.processed_rows ?? 0,
    created: s.created ?? 0,
    updated: s.updated ?? 0,
    duplicate: s.duplicate ?? 0,
    compliance_failed: s.compliance_failed ?? 0,
    pending: s.pending_confirmation ?? s.pending ?? 0,
    errors: s.errors ?? 0,
    success: s.success ?? 0
  };
}
function isTerminal(job) {
  return ["succeeded", "partial", "failed", "cancelled"].includes(jobStatus(job));
}
function ImportWizard({ open, ctx, initialKind = "property", resumeJobId = "", recentJobs = [], onClose, onJob, onComplete }) {
  const [step, setStep] = (0, import_react11.useState)(1);
  const [kind, setKind] = (0, import_react11.useState)(initialKind);
  const [file, setFile] = (0, import_react11.useState)(null);
  const [drag, setDrag] = (0, import_react11.useState)(false);
  const [precheck, setPrecheck] = (0, import_react11.useState)(null);
  const [precheckJob, setPrecheckJob] = (0, import_react11.useState)(null);
  const [mapping, setMapping] = (0, import_react11.useState)({});
  const [dedupe, setDedupe] = (0, import_react11.useState)("skip");
  const [mode, setMode] = (0, import_react11.useState)("auto");
  const [job, setJob] = (0, import_react11.useState)(null);
  const [busy, setBusy] = (0, import_react11.useState)("");
  const [uploadProgress, setUploadProgress] = (0, import_react11.useState)(0);
  const [error, setError] = (0, import_react11.useState)(null);
  const [pollError, setPollError] = (0, import_react11.useState)(null);
  const [receiptBusy, setReceiptBusy] = (0, import_react11.useState)("");
  const inputRef = (0, import_react11.useRef)(null);
  const notifiedRef = (0, import_react11.useRef)(/* @__PURE__ */ new Set());
  const idemRef = (0, import_react11.useRef)(null);
  const resetAll = (0, import_react11.useCallback)(() => {
    setStep(1);
    setKind(initialKind);
    setFile(null);
    setPrecheck(null);
    setPrecheckJob(null);
    setMapping({});
    setDedupe("skip");
    setMode("auto");
    setJob(null);
    setBusy("");
    setUploadProgress(0);
    setError(null);
    setPollError(null);
    idemRef.current = null;
    notifiedRef.current = /* @__PURE__ */ new Set();
  }, [initialKind]);
  const loadJob = (0, import_react11.useCallback)(
    async (jobId) => {
      setBusy("load");
      setError(null);
      setPollError(null);
      try {
        const d = await api.importJob(jobId);
        if (!d || !d.id) throw new Error("未找到导入任务");
        setJob(d);
        setKind(d.kind || kind);
        if (d.status === "precheck" && d.precheck) {
          setPrecheck(d.precheck);
          setPrecheckJob(d);
          initMapping(d.precheck);
          setStep(2);
        } else {
          setPrecheck(d.precheck || null);
          if (d.mapping_json) setMapping(Object.fromEntries(Object.entries(d.mapping_json || {}).map(([raw, can]) => [can, raw])));
          setDedupe(d.dedupe_policy || "skip");
          if (d.precheck) setPrecheckJob({ id: d.id, precheck: d.precheck });
          setStep(3);
          if (POLL_STATUS.includes(d.status)) {
            notifiedRef.current = /* @__PURE__ */ new Set();
            if (onJob) onJob(d.id, d);
          }
        }
        return d;
      } catch (e) {
        setError(e);
        return null;
      } finally {
        setBusy("");
      }
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [kind, onJob]
  );
  const initMapping = (pc2) => {
    const m = {};
    Object.keys(pc2 && pc2.suggested_mapping || {}).forEach((raw) => {
      const can = pc2.suggested_mapping[raw];
      if (can) m[can] = raw;
    });
    (pc2 && pc2.required_columns ? pc2.required_columns : []).forEach((c) => {
      if (m[c] === void 0) m[c] = "";
    });
    setMapping(m);
  };
  (0, import_react11.useEffect)(() => {
    if (!open) return;
    resetAll();
    if (resumeJobId) {
      loadJob(resumeJobId);
    }
  }, [open, resumeJobId]);
  const targets = (0, import_react11.useMemo)(() => {
    const pc2 = precheck || {};
    const set = /* @__PURE__ */ new Set();
    (pc2.required_columns || []).forEach((c) => set.add(c));
    Object.values(pc2.suggested_mapping || {}).forEach((c) => c && set.add(c));
    Object.keys(mapping || {}).forEach((c) => set.add(c));
    return Array.from(set);
  }, [precheck, mapping]);
  const missingRequired = (0, import_react11.useMemo)(() => {
    const pc2 = precheck || {};
    return (pc2.required_columns || []).filter((c) => !mapping[c]);
  }, [precheck, mapping]);
  const columns = precheck && precheck.columns || [];
  (0, import_react11.useEffect)(() => {
    if (!open) return void 0;
    if (!job || !job.id) return void 0;
    if (!POLL_STATUS.includes(job.status)) return void 0;
    let stopped = false;
    let timer = null;
    const tick = async () => {
      if (stopped) return;
      try {
        const d = await api.importJob(job.id);
        if (stopped) return;
        if (d && d.id) {
          setJob(d);
          setPollError(null);
          if (!POLL_STATUS.includes(d.status)) {
            const key = `${d.id}:${d.status}`;
            if (!notifiedRef.current.has(key)) {
              notifiedRef.current.add(key);
              const msg = d.status === "succeeded" ? "导入已完成" : d.status === "partial" ? "导入部分成功：存在未通过/待确认行" : d.status === "failed" ? "导入失败，旧有效版本未被覆盖" : "导入任务已取消";
              ctx.toast(d.status === "succeeded" ? "success" : d.status === "partial" ? "warning" : d.status === "failed" ? "error" : "info", msg, d.error_message ? { detail: d.error_message } : void 0);
            }
            if (onComplete) onComplete(d);
            return;
          }
        }
      } catch (e) {
        if (!stopped) setPollError(e);
      }
      if (!stopped) timer = window.setTimeout(tick, 800);
    };
    timer = window.setTimeout(tick, 800);
    return () => {
      stopped = true;
      if (timer) window.clearTimeout(timer);
    };
  }, [open, job && job.id, job && job.status]);
  const downloadTemplate = async (fmt) => {
    setBusy("template");
    setError(null);
    try {
      const res = await api.importTemplate(kind, fmt);
      saveBlob(res.blob, `${kind}-template.${fmt}`);
      ctx.toast("success", `已下载${labelOf(Object.fromEntries(IMPORT_KINDS.map((k) => [k.value, k.label])), kind, kind)}导入模板（${fmt.toUpperCase()}）`);
    } catch (e) {
      setError(e);
      ctx.toast("error", `模板下载失败：${errorText(e)}`, { error: e });
    } finally {
      setBusy("");
    }
  };
  const pickFile = (f) => {
    if (!f) return;
    const ext = (f.name.split(".").pop() || "").toLowerCase();
    if (!["csv", "xlsx", "xls"].includes(ext)) {
      setError({ _local: true, message: `不支持的文件类型 .${ext}；请选择 .csv / .xlsx / .xls 文件` });
      return;
    }
    if (f.size > 50 * 1024 * 1024) {
      setError({ _local: true, message: "文件超过 50 MB 上限，请拆分后导入" });
      return;
    }
    if (f.size === 0) {
      setError({ _local: true, message: "文件为空，请重新选择" });
      return;
    }
    setFile(f);
    setError(null);
  };
  const runPrecheck = async () => {
    if (busy) return;
    if (!file) {
      setError({ _local: true, message: "请先选择要导入的文件（.csv / .xlsx / .xls）" });
      return;
    }
    setBusy("precheck");
    setError(null);
    setUploadProgress(0);
    try {
      const d = await api.importPrecheck(kind, file, (p) => setUploadProgress(p));
      if (!d || !d.precheck) throw new Error("预检未返回结构信息，请检查文件格式是否与所选类型匹配");
      setPrecheckJob(d);
      setPrecheck(d.precheck);
      initMapping(d.precheck);
      setDedupe("skip");
      setMode(d.precheck.async_recommended ? "auto" : "auto");
      setStep(2);
      ctx.toast("success", `预检完成：共 ${d.precheck.row_count} 行，请核对列映射后提交`);
    } catch (e) {
      setError(e);
      ctx.toast("error", `预检失败：${errorText(e)}`, { error: e });
    } finally {
      setBusy("");
    }
  };
  const runCommit = async () => {
    if (busy || !precheckJob || !precheckJob.id) return;
    if (missingRequired.length) {
      setError({ _local: true, message: `仍缺少必填列映射：${missingRequired.join("、")}` });
      return;
    }
    setBusy("commit");
    setError(null);
    if (!idemRef.current) idemRef.current = genKey("import");
    try {
      const map = {};
      Object.keys(mapping || {}).forEach((can) => {
        const raw = mapping[can];
        if (raw) map[raw] = can;
      });
      const d = await api.importCommit(precheckJob.id, { mapping: Object.keys(map).length ? map : void 0, dedupe_policy: dedupe, mode });
      idemRef.current = null;
      if (!d || !d.id) throw new Error("提交未返回导入任务");
      setJob(d);
      setPrecheck(d.precheck || precheck);
      setStep(3);
      if (onJob) onJob(d.id, d);
      if (POLL_STATUS.includes(d.status)) {
        notifiedRef.current = /* @__PURE__ */ new Set();
        ctx.toast("info", `导入任务已提交（${d.id}），正在后台处理`);
      } else if (d.status === "succeeded") {
        ctx.toast("success", "导入已完成，可下载回执");
      } else if (d.status === "partial") {
        ctx.toast("warning", "导入部分成功，请查看统计并下载错误/待确认回执");
      } else if (d.status === "failed") {
        ctx.toast("error", "导入失败，请查看原因与错误回执；已发布版本未被覆盖");
      } else if (d.status === "cancelled") {
        ctx.toast("info", "导入任务已取消");
      } else {
        ctx.toast("info", `导入任务状态：${d.status_label || d.status}`);
      }
      if (onComplete) onComplete(d);
    } catch (e) {
      setError(e);
      ctx.toast("error", `提交导入失败：${errorText(e)}`, { error: e });
    } finally {
      setBusy("");
    }
  };
  const runAction = async (action) => {
    if (busy || !job) return;
    setBusy("action");
    setError(null);
    setPollError(null);
    try {
      const d = await api.importAction(job.id, action);
      if (!d || !d.id) throw new Error("操作未返回任务信息");
      const isRetry = action === "retry" && d.id !== job.id;
      setJob(d);
      if (isRetry) notifiedRef.current = /* @__PURE__ */ new Set();
      if (onJob) onJob(d.id, d);
      const label = action === "pause" ? "已请求暂停（在行边界生效）" : action === "resume" ? "已恢复任务" : action === "cancel" ? "已请求取消（在行边界生效，已处理结果保留回执）" : "已创建重试任务";
      ctx.toast(action === "cancel" || action === "pause" ? "info" : "success", label);
      if (isTerminal(d) && onComplete) onComplete(d);
    } catch (e) {
      setError(e);
      ctx.toast("error", `操作失败：${errorText(e)}`, { error: e });
    } finally {
      setBusy("");
    }
  };
  const downloadReceipt = async (type) => {
    if (!job || receiptBusy) return;
    setReceiptBusy(type);
    setError(null);
    try {
      const res = await api.importReceipt(job.id, type);
      const label = { errors: "错误行", duplicates: "重复行", success: "成功行", pending: "待确认行", all: "全部行" }[type] || type;
      saveBlob(res.blob, `import-${job.kind || "data"}-${type}.csv`);
      ctx.toast("success", `已下载${label}回执`);
    } catch (e) {
      setError(e);
      ctx.toast("error", `回执下载失败：${errorText(e)}`, { error: e });
    } finally {
      setReceiptBusy("");
    }
  };
  const close = () => {
    if (busy === "precheck" || busy === "commit") return;
    if (onClose) onClose();
  };
  const st = statsOf(job);
  const jobRunning = job && POLL_STATUS.includes(job.status);
  const pc = precheck || {};
  const thresholds = pc.thresholds || {};
  const kindLabel = labelOf(Object.fromEntries(IMPORT_KINDS.map((k) => [k.value, k.label])), kind, kind);
  return /* @__PURE__ */ h(
    Modal,
    {
      open,
      title: "导入数据",
      subtitle: "预检不写主数据；提交后通过校验的行仅进入草稿/待审，不直接发布；失败不覆盖已发布版本",
      size: "wideMax",
      icon: "upload",
      onClose: close,
      dirty: step === 1 && !!file && busy !== "precheck" && busy !== "commit",
      footer: /* @__PURE__ */ h(Fragment, null, step === 1 ? /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(Button, { onClick: close, disabled: !!busy }, "取消"), /* @__PURE__ */ h(Button, { variant: "primary", icon: "search", loading: busy === "precheck", disabled: !!busy || !file, onClick: runPrecheck }, busy === "precheck" ? `预检中 ${uploadProgress}%` : "上传并预检")) : step === 2 ? /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(Button, { onClick: () => setStep(1), disabled: !!busy }, "上一步"), /* @__PURE__ */ h(Button, { variant: "primary", icon: "check", loading: busy === "commit", disabled: !!busy || missingRequired.length > 0, onClick: runCommit }, "确认并提交导入")) : /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(Button, { icon: "refresh", onClick: () => job && loadJob(job.id), disabled: !!busy }, "刷新状态"), /* @__PURE__ */ h(Button, { variant: "primary", onClick: close }, "关闭")))
    },
    /* @__PURE__ */ h("div", { className: "xs-stack xs-stack--sm" }, /* @__PURE__ */ h(Stepper, { steps: STEPS, current: step, label: "导入步骤" }), busy === "load" ? /* @__PURE__ */ h(LoadingBlock, { label: "正在加载导入任务", rows: 4 }) : null, step === 1 ? /* @__PURE__ */ h("div", { className: "xs-stack xs-stack--sm" }, /* @__PURE__ */ h("div", { className: "xs-row xs-row--between" }, /* @__PURE__ */ h("span", { className: "xs-small xs-muted" }, "当前模块建议的导入类型：", /* @__PURE__ */ h("strong", null, kindLabel), "；可修改以导入其他资料。")), /* @__PURE__ */ h("div", { className: "xs-form-grid" }, /* @__PURE__ */ h(Field, { label: "资料类型", htmlFor: "xs-imp-kind", required: true, hint: "产品/物性/配方/工艺/专利/文献各自有对应的标准模板列" }, /* @__PURE__ */ h(Select, { id: "xs-imp-kind", value: kind, onChange: (e) => setKind(e.target.value), disabled: !!busy }, IMPORT_KINDS.map((k) => /* @__PURE__ */ h("option", { key: k.value, value: k.value }, k.label)))), /* @__PURE__ */ h(Field, { label: "下载模板", htmlFor: "xs-imp-template", hint: "模板仅含表头；请按模板填列，避免缺少必填列" }, /* @__PURE__ */ h("div", { className: "xs-row", id: "xs-imp-template" }, /* @__PURE__ */ h(Button, { size: "sm", icon: "download", loading: busy === "template", disabled: !!busy, onClick: () => downloadTemplate("csv") }, "模板 CSV"), /* @__PURE__ */ h(Button, { size: "sm", icon: "download", loading: busy === "template", disabled: !!busy, onClick: () => downloadTemplate("xlsx") }, "模板 XLSX")))), /* @__PURE__ */ h(
      "div",
      {
        className: cx("xs-dropzone", drag ? "is-drag" : ""),
        role: "button",
        tabIndex: 0,
        onClick: () => inputRef.current && inputRef.current.click(),
        onKeyDown: (e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            inputRef.current && inputRef.current.click();
          }
        },
        onDragOver: (e) => {
          e.preventDefault();
          setDrag(true);
        },
        onDragLeave: () => setDrag(false),
        onDrop: (e) => {
          e.preventDefault();
          setDrag(false);
          pickFile(e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0]);
        }
      },
      /* @__PURE__ */ h(
        "input",
        {
          ref: inputRef,
          type: "file",
          accept: ACCEPT2,
          onClick: (e) => e.stopPropagation(),
          onChange: (e) => {
            pickFile(e.target.files && e.target.files[0]);
            e.target.value = "";
          },
          "aria-label": "选择要导入的 CSV 或 Excel 文件"
        }
      ),
      /* @__PURE__ */ h("span", { className: "xs-dropzone__title" }, /* @__PURE__ */ h(Icon, { name: "upload", size: 16 }), " ", file ? `已选择：${file.name}` : "点击选择或拖拽文件到此处"),
      /* @__PURE__ */ h("span", { className: "xs-dropzone__hint" }, file ? `${fmtBytes(file.size)} · 将先做预检，不写入主数据` : "支持 .xlsx / .xls / .csv（UTF-8 或 GBK 自动识别），单个 ≤ 50 MB")
    ), error && error._local ? /* @__PURE__ */ h(Notice, { tone: "warning" }, error.message) : null, error && !error._local ? /* @__PURE__ */ h(ErrorState, { error, title: "操作失败", compact: true, onRetry: file ? runPrecheck : void 0 }) : null, busy === "precheck" ? /* @__PURE__ */ h("div", null, /* @__PURE__ */ h(Progress, { value: uploadProgress, label: "正在上传并预检…" })) : null, /* @__PURE__ */ h(Notice, { tone: "info", title: "导入安全边界" }, "预检阶段不写主数据；提交后通过校验的行以草稿/待审状态写入（source=import，不直接发布）；合规失败/错误行不写主数据并可下载回执。重复键与冲突按去重策略处理；失败/取消不会覆盖已发布版本。"), recentJobs && recentJobs.length ? /* @__PURE__ */ h("div", null, /* @__PURE__ */ h("div", { className: "xs-subsection__title" }, "最近导入任务"), /* @__PURE__ */ h("div", { className: "xs-col xs-col--tight" }, recentJobs.slice(0, 5).map((j) => /* @__PURE__ */ h("div", { className: "xs-row xs-row--between", key: j.id, style: { border: "1px solid var(--xs-color-border-subtle)", borderRadius: "var(--xs-radius-md)", padding: "8px 10px" } }, /* @__PURE__ */ h("div", { className: "xs-grow", style: { minWidth: 0 } }, /* @__PURE__ */ h("div", { className: "xs-small xs-strong" }, j.kind_label || j.kind, " · ", j.original_name || "文件"), /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, /* @__PURE__ */ h("span", { className: "xs-mono" }, j.id), " · ", fmtRelative(j.created_at), " · ", /* @__PURE__ */ h(StatusBadge, { map: IMPORT_STATUS, status: j.status, fallback: j.status_label }))), /* @__PURE__ */ h(Button, { size: "sm", icon: "arrowRight", onClick: () => loadJob(j.id), disabled: !!busy }, "恢复查看"))))) : null) : null, step === 2 && precheck ? /* @__PURE__ */ h("div", { className: "xs-stack xs-stack--sm" }, /* @__PURE__ */ h("div", { className: "xs-row" }, /* @__PURE__ */ h(Badge, { tone: "info" }, pc.kind_label || kindLabel), /* @__PURE__ */ h("span", { className: "xs-small xs-muted" }, "文件：", precheckJob && precheckJob.original_name ? precheckJob.original_name : file ? file.name : "—", " · 共 ", /* @__PURE__ */ h("strong", null, pc.row_count ?? 0), " 行 · ", fmtBytes(pc.size ?? 0)), pc.async_recommended ? /* @__PURE__ */ h(Badge, { tone: "warning", icon: "alert" }, "建议异步") : /* @__PURE__ */ h(Badge, { tone: "success" }, "可同步")), pc.async_recommended ? /* @__PURE__ */ h(Notice, { tone: "warning", title: "文件超过同步阈值" }, "行数 ", pc.row_count, "（阈值 ", thresholds.max_rows ?? "—", "）或大小 ", fmtBytes(pc.size), "（阈值 ", thresholds.max_bytes ? fmtBytes(thresholds.max_bytes) : "—", "）超过同步阈值；选择“自动”将转为后台异步任务，可离开页面后按任务 ID 恢复。") : /* @__PURE__ */ h(Notice, { tone: "info" }, "同步阈值：≤ ", thresholds.max_rows ?? "—", " 行且 ≤ ", thresholds.max_bytes ? fmtBytes(thresholds.max_bytes) : "—", "；选择“自动”时满足阈值将同步执行，否则转后台任务。"), missingRequired.length ? /* @__PURE__ */ h(Notice, { tone: "danger", title: `缺少必填列映射（${missingRequired.length}）` }, missingRequired.join("、"), "。请在下方为这些标准列选择对应的源文件列；未映射必填列无法提交。") : null, (pc.missing_required_columns || []).length ? /* @__PURE__ */ h(Notice, { tone: "warning", title: "预检发现的缺失必填列" }, pc.missing_required_columns.join("、"), "（系统已按列名别名自动建议映射；若源文件确实缺少，请修改文件后重新预检）") : null, /* @__PURE__ */ h("div", null, /* @__PURE__ */ h("div", { className: "xs-subsection__title" }, "列映射（标准列 ← 源文件列）"), /* @__PURE__ */ h("div", { className: "xs-map-grid" }, targets.map((can) => {
      const required = (pc.required_columns || []).includes(can);
      const val = mapping[can] || "";
      return /* @__PURE__ */ h("div", { className: "xs-map-item", key: can }, /* @__PURE__ */ h("label", { className: "xs-map-item__label", htmlFor: `xs-map-${can}` }, can, required ? /* @__PURE__ */ h("span", { style: { color: "var(--xs-color-danger)" } }, " *") : null), /* @__PURE__ */ h(
        Select,
        {
          id: `xs-map-${can}`,
          value: val,
          "aria-invalid": required && !val ? "true" : void 0,
          onChange: (e) => {
            setMapping((m) => ({ ...m, [can]: e.target.value }));
            setError(null);
          }
        },
        /* @__PURE__ */ h("option", { value: "" }, "（不映射）"),
        columns.map((col) => /* @__PURE__ */ h("option", { key: col, value: col }, col)),
        val && !columns.includes(val) ? /* @__PURE__ */ h("option", { value: val }, val, "（不在源文件列中）") : null
      ));
    })), /* @__PURE__ */ h("div", { className: "xs-small xs-muted", style: { marginTop: 6 } }, "源文件列：", columns.length ? columns.join(" / ") : "—", "。同一源列映射到多个标准列时，服务端会以最后一个映射为准或报错；请保持一对一。")), (pc.warnings || []).length ? /* @__PURE__ */ h("div", null, /* @__PURE__ */ h("div", { className: "xs-subsection__title" }, "预检提示（", pc.warning_count ?? (pc.warnings || []).length, "）"), /* @__PURE__ */ h("div", { className: "xs-col xs-col--tight", style: { maxHeight: 160, overflowY: "auto" } }, (pc.warnings || []).slice(0, 20).map((w, i) => /* @__PURE__ */ h("div", { className: "xs-small", key: i, style: { display: "flex", gap: 6, overflowWrap: "anywhere" } }, /* @__PURE__ */ h(Badge, { tone: "warning" }, "提示"), /* @__PURE__ */ h("span", null, w.row_no ? `第 ${w.row_no} 行 · ` : "", w.column ? `${w.column} · ` : "", w.message || w.code || JSON.stringify(w))))), pc.warnings_truncated ? /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "仅展示前 ", (pc.warnings || []).length, " 条；完整错误行请在提交后下载回执。") : null) : null, (pc.sample_rows || []).length ? /* @__PURE__ */ h("div", null, /* @__PURE__ */ h("div", { className: "xs-subsection__title" }, "样例数据（前 ", Math.min(5, (pc.sample_rows || []).length), " 行，按建议映射规范化显示）"), /* @__PURE__ */ h(TableWrap, { label: "预检样例行" }, /* @__PURE__ */ h("thead", null, /* @__PURE__ */ h("tr", null, targets.map((c) => /* @__PURE__ */ h("th", { scope: "col", key: c }, c)))), /* @__PURE__ */ h("tbody", null, (pc.sample_rows || []).slice(0, 5).map((row, i) => /* @__PURE__ */ h("tr", { key: i }, targets.map((c) => /* @__PURE__ */ h("td", { key: c }, row[c] === void 0 || row[c] === null || row[c] === "" ? "—" : String(row[c])))))))) : null, /* @__PURE__ */ h("div", { className: "xs-form-grid" }, /* @__PURE__ */ h(Field, { label: "去重策略", htmlFor: "xs-imp-dedupe", hint: (DEDUPE_OPTIONS.find((x) => x[0] === dedupe) || [])[2] || "" }, /* @__PURE__ */ h(Select, { id: "xs-imp-dedupe", value: dedupe, onChange: (e) => setDedupe(e.target.value) }, DEDUPE_OPTIONS.map(([v, l]) => /* @__PURE__ */ h("option", { key: v, value: v }, l)))), /* @__PURE__ */ h(Field, { label: "执行方式", htmlFor: "xs-imp-mode", hint: (MODE_OPTIONS.find((x) => x[0] === mode) || [])[2] || "" }, /* @__PURE__ */ h(Select, { id: "xs-imp-mode", value: mode, onChange: (e) => setMode(e.target.value) }, MODE_OPTIONS.map(([v, l]) => /* @__PURE__ */ h("option", { key: v, value: v }, l))))), /* @__PURE__ */ h(Notice, { tone: "warning", title: "写入边界" }, "合规校验通过的行仅写入草稿/待审（source=import），不会自动发布；需在对应标签页审核发布后才参与正式匹配。校验失败行进入 compliance_failed/errors，带行号/列/原因，可下载回执。"), error && error._local ? /* @__PURE__ */ h(Notice, { tone: "warning" }, error.message) : null, error && !error._local ? /* @__PURE__ */ h(ErrorState, { error, title: "提交失败（预检结果与映射仍保留）", compact: true, onRetry: runCommit }) : null, busy === "commit" ? /* @__PURE__ */ h("div", { className: "xs-row xs-small xs-muted", role: "status" }, /* @__PURE__ */ h(Progress, { value: 60, label: "正在提交导入…" })) : null) : null, step === 3 && job ? /* @__PURE__ */ h("div", { className: "xs-stack xs-stack--sm" }, /* @__PURE__ */ h("div", { className: "xs-row xs-row--between" }, /* @__PURE__ */ h("div", { className: "xs-row" }, /* @__PURE__ */ h(StatusBadge, { map: IMPORT_STATUS, status: job.status, fallback: job.status_label }), /* @__PURE__ */ h("span", { className: "xs-small xs-muted" }, "任务 ID ", /* @__PURE__ */ h("span", { className: "xs-mono" }, job.id), " ", /* @__PURE__ */ h(CopyText, { text: job.id, label: "复制任务 ID" })), /* @__PURE__ */ h("span", { className: "xs-small xs-muted" }, "· ", job.kind_label || kindLabel, " · ", job.original_name || "文件")), /* @__PURE__ */ h("span", { className: "xs-small xs-muted" }, jobRunning ? `已运行 ${fmtElapsed(job.elapsed_ms || 0)}` : job.finished_at ? `完成于 ${fmtDateTime(job.finished_at)}` : "")), job.status === "succeeded" ? /* @__PURE__ */ h(Notice, { tone: "success", title: "导入已完成" }, "通过校验的行已写入草稿/待审记录，请到对应标签页审核发布后再用于正式匹配。可下载回执核对明细。") : job.status === "partial" ? /* @__PURE__ */ h(Notice, { tone: "warning", title: "导入部分成功" }, "部分行未通过校验或待人工确认；请查看统计并下载错误/待确认回执。失败行未写入主数据，已发布版本未被覆盖。") : job.status === "failed" ? /* @__PURE__ */ h(Notice, { tone: "danger", title: "导入失败" }, "失败原因：", job.error_message || job.error_code || "未知错误", "。失败/已取消不会覆盖已发布版本；修复后可点击“重试”创建新任务，或重新选择文件导入。") : job.status === "cancelled" ? /* @__PURE__ */ h(Notice, { tone: "neutral", title: "任务已取消" }, "已在阶段边界停止；已处理行结果保留，可下载回执查看。") : job.status === "paused" ? /* @__PURE__ */ h(Notice, { tone: "warning", title: "任务已暂停" }, "暂停在行边界生效；点击“恢复”继续处理。已处理行结果保留。") : /* @__PURE__ */ h(Notice, { tone: "info", title: "任务处理中" }, "正在后台处理（", job.status_label || job.status, "）。可以关闭本窗口或离开页面——任务继续运行；稍后可从“最近导入任务”或刷新页面按任务 ID 恢复查看。运行中不会显示为成功。"), /* @__PURE__ */ h("div", null, /* @__PURE__ */ h(
      Progress,
      {
        value: job.progress ?? 0,
        tone: job.status === "failed" ? "danger" : job.status === "succeeded" ? "success" : job.status === "partial" || job.status === "paused" ? "warning" : "info",
        label: `进度 · ${job.status_label || job.status}${jobRunning ? " · 处理中" : ""}`
      }
    ), /* @__PURE__ */ h("div", { className: "xs-row xs-row--between", style: { marginTop: 6 } }, /* @__PURE__ */ h("span", { className: "xs-small xs-muted" }, "已处理 ", st.processed, " / ", st.total, " 行 · 开始 ", job.started_at ? fmtDateTime(job.started_at) : "—", job.finished_at ? ` · 结束 ${fmtDateTime(job.finished_at)}` : ""), /* @__PURE__ */ h("span", { className: "xs-small xs-muted" }, "已耗时 ", fmtElapsed(job.elapsed_ms || 0)))), /* @__PURE__ */ h("div", { className: "xs-import-counts" }, [
      ["total", "总行数", st.total, "neutral"],
      ["processed", "已处理", st.processed, "info"],
      ["created", "新建", st.created, "success"],
      ["updated", "更新", st.updated, "success"],
      ["duplicate", "重复", st.duplicate, "neutral"],
      ["pending", "待人工确认", st.pending, "warning"],
      ["compliance_failed", "合规失败", st.compliance_failed, "danger"],
      ["errors", "错误", st.errors, "danger"]
    ].map(([k, label, value, tone]) => /* @__PURE__ */ h("div", { className: "xs-import-count", key: k }, /* @__PURE__ */ h("div", { className: "xs-import-count__label" }, label, tone === "danger" && value > 0 ? /* @__PURE__ */ h("span", { style: { color: "var(--xs-color-danger)" } }, " ⚠") : null), /* @__PURE__ */ h("div", { className: "xs-import-count__value", style: tone === "danger" && value > 0 ? { color: "var(--xs-color-danger)" } : void 0 }, value)))), job.error_message && job.status !== "failed" ? /* @__PURE__ */ h(Notice, { tone: "warning", title: "任务提示" }, job.error_message) : null, pollError ? /* @__PURE__ */ h(ErrorState, { error: pollError, title: "状态轮询失败（将自动重试）", compact: true, onRetry: () => setPollError(null) }) : null, /* @__PURE__ */ h("div", { className: "xs-row" }, job.can_pause ? /* @__PURE__ */ h(Button, { icon: "pause", loading: busy === "action", disabled: !!busy, onClick: () => runAction("pause") }, "暂停") : null, job.can_resume ? /* @__PURE__ */ h(Button, { icon: "play", loading: busy === "action", disabled: !!busy, onClick: () => runAction("resume") }, "恢复") : null, job.can_cancel ? /* @__PURE__ */ h(Button, { variant: "danger-ghost", icon: "stop", loading: busy === "action", disabled: !!busy, onClick: () => runAction("cancel") }, "取消任务") : null, job.can_retry ? /* @__PURE__ */ h(Button, { icon: "refresh", loading: busy === "action", disabled: !!busy, onClick: () => runAction("retry") }, "重试（新建任务）") : null, /* @__PURE__ */ h(Button, { icon: "refresh", disabled: !!busy, onClick: () => loadJob(job.id) }, "刷新状态")), job.receipt_available && isTerminal(job) ? /* @__PURE__ */ h("div", null, /* @__PURE__ */ h("div", { className: "xs-subsection__title" }, "下载回执（CSV）"), /* @__PURE__ */ h("div", { className: "xs-row" }, /* @__PURE__ */ h(Button, { size: "sm", icon: "download", loading: receiptBusy === "errors", disabled: !!receiptBusy || !(st.errors + st.compliance_failed), onClick: () => downloadReceipt("errors"), title: !(st.errors + st.compliance_failed) ? "没有错误/合规失败行" : "" }, "错误行（", st.errors + st.compliance_failed, "）"), /* @__PURE__ */ h(Button, { size: "sm", icon: "download", loading: receiptBusy === "duplicates", disabled: !!receiptBusy || !st.duplicate, onClick: () => downloadReceipt("duplicates"), title: !st.duplicate ? "没有重复行" : "" }, "重复行（", st.duplicate, "）"), /* @__PURE__ */ h(Button, { size: "sm", icon: "download", loading: receiptBusy === "success", disabled: !!receiptBusy || !st.success, onClick: () => downloadReceipt("success"), title: !st.success ? "没有成功行" : "" }, "成功行（", st.success, "）"), /* @__PURE__ */ h(Button, { size: "sm", icon: "download", loading: receiptBusy === "pending", disabled: !!receiptBusy || !st.pending, onClick: () => downloadReceipt("pending"), title: !st.pending ? "没有待确认行" : "" }, "待确认行（", st.pending, "）"), /* @__PURE__ */ h(Button, { size: "sm", variant: "ghost", icon: "download", loading: receiptBusy === "all", disabled: !!receiptBusy, onClick: () => downloadReceipt("all") }, "全部行"))) : jobRunning ? /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "任务完成后可下载错误 / 重复 / 成功 / 待确认行回执；运行中不提供成功回执，避免把未完成当成功。") : null, job.retried_from ? /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "重试来源任务：", /* @__PURE__ */ h("span", { className: "xs-mono" }, job.retried_from)) : null, jobRunning ? /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "轮询间隔 0.8 秒；关闭窗口不会取消任务。刷新或重新进入基础资料后，会按任务 ID 自动恢复查看。") : null, error && error._local ? /* @__PURE__ */ h(Notice, { tone: "warning" }, error.message) : null, error && !error._local ? /* @__PURE__ */ h(ErrorState, { error, title: "操作失败", compact: true }) : null) : null)
  );
}

// plugins/xiaosu-workbench/client/src/pages/PropertyDatasheet.jsx
var import_react12 = require("react");
var CONDITION_SUFFIX = {
  temperature_c: " °C",
  load_mpa: " MPa",
  load_kg: " kg",
  thickness_mm: " mm",
  humidity_pct: "% RH",
  duration_h: " h",
  time_h: " h"
};
var CONDITION_LABELS = {
  medium: "介质",
  property_measured: "测试项目",
  color: "颜色",
  specimen: "试样",
  orientation: "方向",
  method: "方法",
  stress_mpa: "应力"
};
var CONDITION_ORDER = [
  "temperature_c",
  "duration_h",
  "time_h",
  "humidity_pct",
  "load_mpa",
  "load_kg",
  "thickness_mm",
  "medium",
  "property_measured",
  "color",
  "specimen",
  "orientation",
  "method",
  "stress_mpa"
];
function conditionText(condition) {
  if (!condition || typeof condition !== "object" || Array.isArray(condition)) return "未注明";
  const entries = Object.entries(condition).filter(([, v]) => v !== null && v !== void 0 && v !== "");
  if (!entries.length) return "未注明";
  const rank = (key) => {
    const i = CONDITION_ORDER.indexOf(key);
    return i === -1 ? CONDITION_ORDER.length : i;
  };
  entries.sort(([a], [b]) => rank(a) - rank(b) || a.localeCompare(b));
  return entries.map(([key, value]) => {
    const shown = valueLabel(value);
    if (Object.prototype.hasOwnProperty.call(CONDITION_SUFFIX, key)) return `${shown}${CONDITION_SUFFIX[key]}`;
    if (CONDITION_LABELS[key]) return `${CONDITION_LABELS[key]}：${shown}`;
    return `${key}=${shown}`;
  }).join("；");
}
function resultText(row) {
  if (row.value_num !== null && row.value_num !== void 0 && row.value_num !== "") return valueLabel(row.value_num);
  if (row.value_text !== null && row.value_text !== void 0 && String(row.value_text).trim() !== "") return String(row.value_text);
  return "—";
}
function unitText(row) {
  const unit = row.unit === null || row.unit === void 0 ? "" : String(row.unit).trim();
  return unit || "—";
}
function nonTypicalLabel(row) {
  const type = row.value_type || "typical";
  if (type === "typical") return "";
  return row.value_type_label || row.value_type || "";
}
function ProductImage({ product }) {
  const [failed, setFailed] = (0, import_react12.useState)(false);
  if (failed) {
    return /* @__PURE__ */ h("div", { className: "xs-datasheet-swatch", style: { background: product.color_hex || "var(--xs-color-bg-subtle)" }, "aria-hidden": "true" }, /* @__PURE__ */ h("span", null, product.polymer_code || product.grade_code || "材料"));
  }
  return /* @__PURE__ */ h(
    "img",
    {
      className: "xs-datasheet-photo",
      src: api.productImageUrl(product.id),
      alt: `${product.grade_code || product.name || "产品"} 参考图（示意，不代表真实色号或材料结论）`,
      onError: () => setFailed(true)
    }
  );
}
function ProductHeader({ product, propertyCount }) {
  const p = product;
  const features = Array.isArray(p.features) ? p.features.filter(Boolean) : [];
  const applications = Array.isArray(p.application_tags) ? p.application_tags.filter(Boolean) : [];
  const processes = Array.isArray(p.process_methods) ? p.process_methods.filter(Boolean).join("、") : "";
  const compliance = Array.isArray(p.compliance) ? p.compliance.filter(Boolean).join("、") : "";
  const validity = p.valid_to ? `${p.valid_from || "—"} 至 ${p.valid_to}` : p.valid_from ? `${p.valid_from} 起长期有效` : "—";
  return /* @__PURE__ */ h(Card, { className: "xs-datasheet-hero", pad: false }, /* @__PURE__ */ h("div", { className: "xs-datasheet-hero__body" }, /* @__PURE__ */ h("div", { className: "xs-datasheet-hero__media" }, /* @__PURE__ */ h(ProductImage, { product: p })), /* @__PURE__ */ h("div", { className: "xs-datasheet-hero__main" }, /* @__PURE__ */ h("div", { className: "xs-datasheet-hero__eyebrow" }, "物性表 · 已发布"), /* @__PURE__ */ h("div", { className: "xs-datasheet-hero__titleline" }, /* @__PURE__ */ h("h2", { className: "xs-datasheet-hero__title" }, p.grade_code || p.name || "未命名产品"), p.is_demo ? /* @__PURE__ */ h(Badge, { tone: "warning" }, "演示数据") : null), /* @__PURE__ */ h("div", { className: "xs-datasheet-hero__name" }, p.name || "—"), /* @__PURE__ */ h("dl", { className: "xs-datasheet-hero__meta" }, /* @__PURE__ */ h("div", null, /* @__PURE__ */ h("dt", null, "供应商"), /* @__PURE__ */ h("dd", null, p.supplier || "—")), /* @__PURE__ */ h("div", null, /* @__PURE__ */ h("dt", null, "聚合物 / 材料类别"), /* @__PURE__ */ h("dd", null, [p.polymer_code, p.material_category].filter(Boolean).join(" · ") || "—")), /* @__PURE__ */ h("div", null, /* @__PURE__ */ h("dt", null, "增强 / 颜色"), /* @__PURE__ */ h("dd", null, [p.reinforcement, p.color].filter(Boolean).join(" · ") || "—")), /* @__PURE__ */ h("div", null, /* @__PURE__ */ h("dt", null, "成型工艺"), /* @__PURE__ */ h("dd", null, processes || "—")), /* @__PURE__ */ h("div", null, /* @__PURE__ */ h("dt", null, "合规"), /* @__PURE__ */ h("dd", null, compliance || "—")), /* @__PURE__ */ h("div", null, /* @__PURE__ */ h("dt", null, "版本 / 有效期"), /* @__PURE__ */ h("dd", null, `v${p.version_no ?? "—"} · ${validity}`))), features.length ? /* @__PURE__ */ h("div", { className: "xs-datasheet-tags" }, /* @__PURE__ */ h("span", { className: "xs-datasheet-tags__label" }, "特性"), features.map((f) => /* @__PURE__ */ h("span", { className: "xs-datasheet-tag", key: `feature-${f}` }, f))) : null, applications.length ? /* @__PURE__ */ h("div", { className: "xs-datasheet-tags" }, /* @__PURE__ */ h("span", { className: "xs-datasheet-tags__label" }, "典型应用"), applications.map((a) => /* @__PURE__ */ h("span", { className: "xs-datasheet-tag", key: `application-${a}` }, a))) : null, /* @__PURE__ */ h("div", { className: "xs-datasheet-hero__count" }, `${propertyCount} 项已发布有效物性`))));
}
function PropertyTable({ detail }) {
  const groups = Array.isArray(detail.groups) ? detail.groups : [];
  const count = Number(detail.property_count || 0);
  const grade = detail.product ? detail.product.grade_code || detail.product.name || "" : "";
  if (!groups.length || !count) {
    return /* @__PURE__ */ h(Card, { className: "xs-datasheet-tablecard" }, /* @__PURE__ */ h(EmptyState2, { compact: true, icon: "chart", title: "该产品暂无可展示的已发布物性", description: "仅已发布且在有效期内的物性记录会出现在物性表中；可前往物性记录视图查看草稿、待审或已过期数据。" }));
  }
  return /* @__PURE__ */ h(Card, { className: "xs-datasheet-tablecard", pad: false }, /* @__PURE__ */ h("div", { className: "xs-datasheet-tablecard__head" }, /* @__PURE__ */ h("div", null, /* @__PURE__ */ h("h2", null, "物性表"), /* @__PURE__ */ h("p", null, "按性能分类展示已发布有效记录；不同测试条件、测试方法或来源的数据不合并、不换算、不直接比较。")), /* @__PURE__ */ h(Badge, { tone: "neutral" }, `${count} 项`)), /* @__PURE__ */ h("div", { className: "xs-datasheet-table-scroll", role: "region", "aria-label": `${grade} 物性表`, tabIndex: 0 }, /* @__PURE__ */ h("table", { className: "xs-datasheet-table" }, /* @__PURE__ */ h("caption", { className: "xs-sr-only" }, `${grade} 的物性表：物性、测试条件、测试方法、测试结果、测试单位`), /* @__PURE__ */ h("thead", null, /* @__PURE__ */ h("tr", null, /* @__PURE__ */ h("th", { scope: "col" }, "物性"), /* @__PURE__ */ h("th", { scope: "col" }, "测试条件"), /* @__PURE__ */ h("th", { scope: "col" }, "测试方法"), /* @__PURE__ */ h("th", { scope: "col" }, "测试结果"), /* @__PURE__ */ h("th", { scope: "col" }, "测试单位"))), groups.map((group) => /* @__PURE__ */ h("tbody", { key: group.code }, /* @__PURE__ */ h("tr", { className: "xs-datasheet-group-row" }, /* @__PURE__ */ h("th", { colSpan: 5, scope: "colgroup" }, group.label || group.code)), (group.items || []).map((block) => {
    const rows = Array.isArray(block.rows) ? block.rows : [];
    return rows.map((row, idx) => {
      const label = nonTypicalLabel(row);
      return /* @__PURE__ */ h("tr", { key: row.id || `${block.property_code}-${idx}` }, idx === 0 ? /* @__PURE__ */ h("th", { className: "xs-datasheet-prop", rowSpan: rows.length, scope: "rowgroup" }, /* @__PURE__ */ h("div", null, block.label || block.property_code), /* @__PURE__ */ h("div", { className: "xs-datasheet-prop__code" }, block.property_code)) : null, /* @__PURE__ */ h("td", null, conditionText(row.condition)), /* @__PURE__ */ h("td", null, row.test_standard && String(row.test_standard).trim() ? String(row.test_standard).trim() : "未注明"), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("div", { className: "xs-datasheet-value" }, /* @__PURE__ */ h("span", { className: "xs-datasheet-value__num" }, resultText(row)), label ? /* @__PURE__ */ h(Badge, { tone: "info" }, label) : null)), /* @__PURE__ */ h("td", { className: "xs-datasheet-unit" }, unitText(row)));
    });
  }))))), /* @__PURE__ */ h("div", { className: "xs-datasheet-footnote", role: "note" }, /* @__PURE__ */ h("strong", null, "典型值说明："), "典型值仅用于选材参考，不等同保证值；测试条件或方法缺失的项目显示为“未注明”，正式选型请以供应商数据表或实测复核为准。"));
}
function NotFoundCard({ onFirst, onShowRecords, hasProducts }) {
  return /* @__PURE__ */ h(Card, null, /* @__PURE__ */ h(
    EmptyState2,
    {
      icon: "search",
      title: "404 · 物性表不存在或不可见",
      description: "该产品可能未发布、已过期、已退役，或链接有误。物性表仅展示已发布且当前有效的产品。",
      action: /* @__PURE__ */ h("div", { className: "xs-row" }, hasProducts ? /* @__PURE__ */ h(Button, { variant: "primary", icon: "arrowRight", onClick: onFirst }, "查看首个可用产品") : null, onShowRecords ? /* @__PURE__ */ h(Button, { icon: "file", onClick: onShowRecords }, "前往物性记录") : null)
    }
  ));
}
function PropertyDatasheet({ productId, refreshKey = 0, onSelect, onShowRecords }) {
  const [search, setSearch] = (0, import_react12.useState)("");
  const catalogRes = useResource(() => api.datasheets(), [refreshKey]);
  const items = (0, import_react12.useMemo)(() => listOf(catalogRes.data), [catalogRes.data]);
  const catalogLoading = catalogRes.loading && !catalogRes.data;
  const catalogFailed = !!catalogRes.error && !catalogRes.data;
  const wantedId = (productId || "").trim();
  (0, import_react12.useEffect)(() => {
    if (catalogLoading || catalogFailed || !items.length) return;
    if (!wantedId) {
      onSelect(items[0].id, { replace: true });
      return;
    }
    if (items.some((p) => p.id === wantedId)) onSelect(wantedId, { sync: false });
  }, [items, wantedId, catalogLoading, catalogFailed]);
  const detailRes = useResource(async () => {
    if (!wantedId) return null;
    return api.datasheet(wantedId);
  }, [wantedId, refreshKey]);
  const filtered = (0, import_react12.useMemo)(() => {
    const kw = search.trim().toLowerCase();
    if (!kw) return items;
    return items.filter((p) => [p.grade_code, p.name, p.supplier, p.polymer_code, p.material_category].filter(Boolean).join(" ").toLowerCase().includes(kw));
  }, [items, search]);
  if (catalogFailed) {
    return /* @__PURE__ */ h(ErrorState, { error: catalogRes.error, title: "物性表目录加载失败", onRetry: catalogRes.reload });
  }
  if (catalogLoading) {
    return /* @__PURE__ */ h(Card, null, /* @__PURE__ */ h(LoadingBlock, { label: "正在加载物性表目录", rows: 4 }));
  }
  if (!items.length) {
    return /* @__PURE__ */ h(Card, null, /* @__PURE__ */ h(
      EmptyState2,
      {
        icon: "chart",
        title: "暂无已发布的物性表",
        description: "物性表仅展示已发布且当前有效的产品。请先在物性记录中完成审核发布，或通过导入并发布产品与物性数据。",
        action: onShowRecords ? /* @__PURE__ */ h(Button, { variant: "primary", icon: "file", onClick: onShowRecords }, "前往物性记录") : null
      }
    ));
  }
  const listed = items.some((p) => p.id === wantedId);
  const notFound = !!wantedId && !listed;
  const detail = detailRes.data && detailRes.data.product && detailRes.data.product.id === wantedId ? detailRes.data : null;
  const detailNotFound = !!(detailRes.error && (detailRes.error.status === 404 || detailRes.error.code === "NOT_FOUND"));
  let right;
  if (!wantedId) {
    right = /* @__PURE__ */ h(Card, null, /* @__PURE__ */ h(LoadingBlock, { label: "正在加载物性表", rows: 4 }));
  } else if (notFound || detailNotFound) {
    right = /* @__PURE__ */ h(
      NotFoundCard,
      {
        hasProducts: items.length > 0,
        onFirst: () => onSelect(items[0].id),
        onShowRecords
      }
    );
  } else if (!detail) {
    if (detailRes.error) {
      right = /* @__PURE__ */ h(ErrorState, { error: detailRes.error, title: "物性表加载失败", onRetry: detailRes.reload });
    } else {
      right = /* @__PURE__ */ h(Card, null, /* @__PURE__ */ h(LoadingBlock, { label: "正在加载物性表", rows: 5 }));
    }
  } else {
    const count = Number(detail.property_count ?? 0);
    right = /* @__PURE__ */ h("div", { className: "xs-datasheet__stack" }, /* @__PURE__ */ h(ProductHeader, { product: detail.product, propertyCount: count }), /* @__PURE__ */ h(PropertyTable, { detail }));
  }
  return /* @__PURE__ */ h("div", { className: "xs-datasheet" }, /* @__PURE__ */ h("aside", { className: "xs-datasheet__nav", "aria-label": "物性表产品目录" }, /* @__PURE__ */ h("div", { className: "xs-datasheet__nav-head" }, /* @__PURE__ */ h("div", { className: "xs-datasheet-nav__title" }, /* @__PURE__ */ h("span", null, "产品目录"), /* @__PURE__ */ h("span", { className: "xs-datasheet-nav__count" }, items.length)), /* @__PURE__ */ h(
    Input,
    {
      type: "search",
      value: search,
      onChange: (e) => setSearch(e.target.value),
      placeholder: "搜索牌号 / 名称 / 供应商",
      "aria-label": "搜索物性表产品"
    }
  ), /* @__PURE__ */ h("div", { className: "xs-datasheet-nav__hint" }, search.trim() ? `匹配 ${filtered.length} / ${items.length} 个产品` : "仅显示已发布且有效的产品")), /* @__PURE__ */ h("div", { className: "xs-datasheet-nav__list", role: "list" }, filtered.length ? filtered.map((p) => {
    const active = p.id === wantedId;
    return /* @__PURE__ */ h("div", { role: "listitem", key: p.id }, /* @__PURE__ */ h(
      "button",
      {
        type: "button",
        className: cx("xs-datasheet-nav__item", active ? "xs-datasheet-nav__item--active" : ""),
        "aria-current": active ? "true" : void 0,
        onClick: () => {
          if (!active) onSelect(p.id);
        }
      },
      /* @__PURE__ */ h("span", { className: "xs-datasheet-nav__grade" }, p.grade_code || p.name || "未命名产品"),
      /* @__PURE__ */ h("span", { className: "xs-datasheet-nav__name" }, p.name || "—"),
      /* @__PURE__ */ h("span", { className: "xs-datasheet-nav__meta" }, /* @__PURE__ */ h("span", null, p.supplier || "—"), /* @__PURE__ */ h("span", { className: "xs-mono" }, p.property_count ?? 0, " 项"))
    ));
  }) : /* @__PURE__ */ h("div", { className: "xs-datasheet-nav__empty" }, "没有匹配“", search.trim(), "”的产品；右侧仍保留当前选中的物性表。"))), /* @__PURE__ */ h("section", { className: "xs-datasheet__content", "aria-label": "物性表详情", "aria-live": "polite" }, right));
}

// plugins/xiaosu-workbench/client/src/pages/MasterDataPage.jsx
var TABS = [
  { id: "products", label: "产品库", icon: "database", resource: "products", importKind: "product" },
  { id: "property", label: "物性表", icon: "chart", resource: "property-values", importKind: "property" },
  { id: "formula", label: "配方库", icon: "layers", resource: "formulas", importKind: "formula" },
  { id: "process", label: "工艺说明", icon: "clock", resource: "process-windows", importKind: "process" },
  { id: "patents", label: "专利与标准", icon: "book", importKind: "patent" }
];
var TAB_BY_ID = Object.fromEntries(TABS.map((t) => [t.id, t]));
var MD_STATUS_OPTIONS = ["draft", "pending_review", "approved", "published", "expired", "superseded", "archived", "rejected"];
var KA_STATUS_OPTIONS = ["published", "pending_review", "approved", "rejected", "extracted", "superseded", "expired", "retired", "archived"];
var ROLE_MAP = {
  base_polymer: "基体聚合物",
  compatibilizer: "相容剂",
  flame_retardant: "阻燃剂",
  filler: "填料",
  impact_modifier: "增韧剂",
  stabilizer: "稳定剂",
  lubricant: "润滑剂",
  pigment: "着色剂",
  other: "其他"
};
var ACTION_META2 = {
  "submit-review": { label: "提交审核", title: "提交审核", bodyKey: "", required: false, tone: "primary", noInput: true, hint: "提交后进入待审核状态，需审核角色通过并由发布角色发布后生效。" },
  approve: { label: "审核通过", title: "审核通过", bodyKey: "comment", required: false, tone: "primary", placeholder: "可填写审核意见（可选）…", hint: "审核通过后进入“已审核待发布”；创建人不能审核自己创建的记录（服务端强制）。" },
  publish: { label: "发布", title: "发布", bodyKey: "comment", required: false, tone: "primary", placeholder: "可填写发布说明（可选）…", hint: "发布后记录对外生效；已发布内容不可原地修改，修订请创建新版本/草稿。" },
  retire: { label: "退役", title: "退役", bodyKey: "reason", required: true, tone: "danger", placeholder: "请填写退役原因（必填，将写入审计）…", hint: "退役后不再参与正式匹配；历史方案/报告引用仍保留，旧有效版本不被覆盖。" }
};
var JOB_POLL = ["queued", "running", "paused"];
function readLS3(key, fallback) {
  try {
    const raw = window.localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch (e) {
    return fallback;
  }
}
function writeLS3(key, value) {
  try {
    if (!value) window.localStorage.removeItem(key);
    else window.localStorage.setItem(key, JSON.stringify(value));
  } catch (e) {
  }
}
function normalizeTab(t) {
  const s = String(t || "").toLowerCase();
  if (["products", "product", "产品库"].includes(s)) return "products";
  if (["property", "properties", "property-values", "物性表"].includes(s)) return "property";
  if (["formula", "formulas", "配方库"].includes(s)) return "formula";
  if (["process", "process-windows", "工艺说明"].includes(s)) return "process";
  if (["patents", "patent", "standard", "standards", "专利与标准"].includes(s)) return "patents";
  return "products";
}
function conditionText2(cond) {
  if (!cond || typeof cond !== "object") return cond ? String(cond) : "—";
  const keys = Object.keys(cond).filter((k) => cond[k] !== null && cond[k] !== void 0 && cond[k] !== "");
  if (!keys.length) return "—";
  return keys.map((k) => {
    const v = cond[k];
    return `${k}=${typeof v === "object" ? JSON.stringify(v) : v}`;
  }).join("，");
}
function actionLabels(actions, resource) {
  const a = actions || {};
  const out = [];
  if (a.submit_review) out.push("submit-review");
  if (a.approve) out.push("approve");
  if (a.publish) out.push("publish");
  if (a.retire) out.push("retire");
  return out;
}
function deriveActions(item, kind, ctx) {
  if (!item) return {};
  if (item.allowed_actions) return item.allowed_actions;
  const status = item.status;
  const canWrite = ctx.can("master_data.write");
  const canReview = ctx.can("master_data.review");
  const canPublish = ctx.can("master_data.publish");
  const meId = ctx.me ? ctx.me.id : "";
  const notCreator = !item.created_by || item.created_by !== meId;
  const notCreatorRev = kind === "products" || kind === "formula" ? notCreator : true;
  return {
    submit_review: !!(canWrite && ["draft", "rejected"].includes(status)),
    approve: !!(canReview && status === "pending_review" && notCreatorRev),
    publish: !!(canPublish && status === "approved" && notCreatorRev),
    retire: !!(canPublish && ["published", "approved"].includes(status))
  };
}
function MdActionModal({ action, target, ctx, onClose, onDone }) {
  const meta = action ? ACTION_META2[action] : null;
  const [text, setText] = (0, import_react13.useState)("");
  const [busy, setBusy] = (0, import_react13.useState)(false);
  const [error, setError] = (0, import_react13.useState)(null);
  (0, import_react13.useEffect)(() => {
    if (action) {
      setText("");
      setError(null);
      setBusy(false);
    }
  }, [action, target && target.id]);
  if (!action || !target || !meta) return null;
  const submit = async () => {
    if (busy) return;
    if (meta.required && !text.trim()) {
      setError({ _local: true, message: "请填写原因（必填）" });
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const body = meta.noInput ? {} : { [meta.bodyKey]: text.trim() };
      await api.mdAction(target.resource, target.id, action, body);
      ctx.toast("success", `${meta.title}成功：${target.title || target.id}`);
      onDone(action);
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };
  return /* @__PURE__ */ h(
    Modal,
    {
      open: !!action,
      title: `${meta.title} · ${target.title || target.id}`,
      subtitle: `当前状态：${target.status_label || MD_STATUS[target.status] && MD_STATUS[target.status].label || target.status || "—"}`,
      size: "wide",
      icon: meta.tone === "danger" ? "alert" : "shield",
      onClose: () => !busy && onClose(),
      footer: /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(Button, { onClick: onClose, disabled: busy }, "取消"), /* @__PURE__ */ h(Button, { variant: meta.tone, icon: action === "retire" ? "archive" : "check", loading: busy, disabled: busy, onClick: submit }, "确认", meta.label))
    },
    /* @__PURE__ */ h("div", { className: "xs-stack xs-stack--sm" }, /* @__PURE__ */ h(Notice, { tone: meta.tone === "danger" ? "warning" : "info" }, meta.hint), !meta.noInput ? /* @__PURE__ */ h(Field, { label: meta.bodyKey === "reason" ? "原因（必填）" : "审核/发布意见（可选）", htmlFor: "xs-md-action-text", required: meta.required, error: error && error._local ? error.message : "" }, /* @__PURE__ */ h(Textarea, { id: "xs-md-action-text", rows: 4, value: text, onChange: (e) => {
      setText(e.target.value);
      setError(null);
    }, placeholder: meta.placeholder, autoFocus: true, "data-autofocus": "true" })) : null, error && !error._local ? /* @__PURE__ */ h(Notice, { tone: "danger", title: "操作失败" }, errorText(error), errorMeta(error) ? /* @__PURE__ */ h("div", { className: "xs-small xs-mono" }, errorMeta(error)) : null) : null)
  );
}
function MdDetailDrawer({ kind, id, ctx, open, onClose, onAction, refreshKey }) {
  const tab = TAB_BY_ID[kind] || TABS[0];
  const res = useResource(() => id && kind !== "patents" ? api.mdItem(tab.resource, id) : Promise.resolve(null), [kind, id, ctx.pageNonce, refreshKey]);
  const d = res.data || null;
  const actions = d ? d.allowed_actions || deriveActions(d, kind, ctx) : {};
  const acts = actionLabels(actions, tab.resource);
  const canAny = acts.length > 0;
  const [imgError, setImgError] = (0, import_react13.useState)(false);
  (0, import_react13.useEffect)(() => {
    setImgError(false);
  }, [id]);
  const title = !d && res.loading ? "加载中…" : kind === "products" ? d && d.name ? `${d.name}（${d.grade_code || ""}）` : "产品详情" : kind === "property" ? d && (d.property_name || d.property_label || d.property_code) : kind === "formula" ? d && `${d.formula_code || "配方"} · v${d.version_no ?? "—"}` : d && `工艺窗口 · ${d.product_grade_code || d.basis_formula_ref || d.window_group_id || ""}`;
  const subtitle = d && kind === "products" ? `${d.supplier || "—"} · ${d.polymer_code || "—"} · v${d.version_no ?? 1}` : d && kind === "property" ? `${d.product_grade_code || d.product_name || ""} · ${d.property_code || ""}` : d && kind === "formula" ? `${d.product_name || d.product_grade_code || ""} · 状态 ${d.status_label || d.status}` : d && kind === "process" ? `${d.basis_formula_ref || "—"} · ${d.param_count ?? (d.params || []).length} 个参数 · v${d.version_no ?? 1}` : "";
  const actionBtn = (act, variant, icon) => /* @__PURE__ */ h(Button, { size: "sm", variant, icon, onClick: () => onAction(act, { resource: tab.resource, id: d.id || d.window_group_id || id, title, status: d.status, status_label: d.status_label }) }, ACTION_META2[act].label);
  return /* @__PURE__ */ h(
    Drawer,
    {
      open,
      title,
      subtitle,
      size: "lg",
      icon: tab.icon,
      onClose,
      footer: d ? /* @__PURE__ */ h(Fragment, null, actions.submit_review ? actionBtn("submit-review", "secondary", "send") : null, actions.approve ? actionBtn("approve", "primary", "check") : null, actions.publish ? actionBtn("publish", "primary", "upload") : null, actions.retire ? actionBtn("retire", "danger-ghost", "archive") : null, /* @__PURE__ */ h(Button, { size: "sm", icon: "refresh", onClick: res.reload }, "刷新"), /* @__PURE__ */ h(Button, { size: "sm", onClick: onClose }, "关闭")) : /* @__PURE__ */ h(Button, { onClick: onClose }, "关闭")
    },
    res.loading && !d ? /* @__PURE__ */ h(LoadingBlock, { label: "正在加载详情", rows: 5 }) : res.error && !d ? /* @__PURE__ */ h(ErrorState, { error: res.error, title: "详情加载失败", onRetry: res.reload }) : d ? /* @__PURE__ */ h("div", { className: "xs-stack xs-stack--sm" }, /* @__PURE__ */ h("div", { className: "xs-row" }, /* @__PURE__ */ h(StatusBadge, { map: MD_STATUS, status: d.status, fallback: d.status_label }), d.version_no !== void 0 && d.version_no !== null ? /* @__PURE__ */ h(Badge, { tone: "neutral", icon: "layers" }, "v", d.version_no) : null, d.is_demo ? /* @__PURE__ */ h(Badge, { tone: "warning" }, "演示数据") : null, kind === "products" && d.cost_masked ? /* @__PURE__ */ h(Badge, { tone: "warning", icon: "lock" }, "成本/配方比例已掩码") : null, kind === "formula" && d.masked ? /* @__PURE__ */ h(Badge, { tone: "warning", icon: "lock" }, "比例与成本已掩码") : null, !canAny ? /* @__PURE__ */ h("span", { className: "xs-small xs-muted" }, /* @__PURE__ */ h(Icon, { name: "lock", size: 12 }), " 当前角色/状态下无可执行动作（需对应审核/发布权限，或记录处于不可操作状态）") : null), kind === "products" ? /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h("div", { className: "xs-row xs-row--top", style: { alignItems: "flex-start", gap: 16 } }, !imgError ? /* @__PURE__ */ h("img", { className: "xs-product-thumb", src: api.productImageUrl(d.id), alt: `${d.name || d.grade_code || "产品"} 参考图（示意，不代表真实色号或材料结论）`, onError: () => setImgError(true) }) : /* @__PURE__ */ h("div", { className: "xs-product-thumb xs-row", style: { justifyContent: "center", margin: 0 } }, /* @__PURE__ */ h("span", { className: "xs-small xs-muted" }, "参考图不可用")), /* @__PURE__ */ h("div", { className: "xs-grow" }, /* @__PURE__ */ h(
      DetailList,
      {
        columns: 2,
        items: [
          { label: "牌号", value: d.grade_code },
          { label: "产品名称", value: d.name },
          { label: "供应商", value: d.supplier },
          { label: "聚合物", value: d.polymer_code },
          { label: "材料类别", value: d.material_category || "—" },
          { label: "增强/填充", value: d.reinforcement || "—" },
          { label: "颜色", value: d.color || "—" },
          { label: "工艺方法", value: valueLabel(d.process_methods) },
          { label: "应用标签", value: valueLabel(d.application_tags) },
          { label: "特性", value: valueLabel(d.features) },
          { label: "合规", value: valueLabel(d.compliance) },
          { label: "供应/商业/可用", value: `${d.supplier_status || "—"} / ${d.commercial_status || "—"} / ${d.availability_status || "—"}` }
        ]
      }
    ))), /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "参考图为示意 SVG，仅用于识别卡片；相同外观不等于同一牌号。"), /* @__PURE__ */ h(Card, { title: "成本与有效性" }, /* @__PURE__ */ h(
      DetailList,
      {
        columns: 2,
        items: [
          { label: "成本区间（非报价）", value: d.cost_masked ? /* @__PURE__ */ h("span", { className: "xs-mask" }, "•••") : fmtCost(d.cost_min, d.cost_max, d.cost_currency) },
          { label: "成本口径", value: d.cost_masked ? /* @__PURE__ */ h("span", { className: "xs-mask" }, "•••") : d.cost_basis || "—" },
          { label: "有效期", value: `${d.valid_from || "—"} ~ ${d.valid_to || "长期"}` },
          { label: "物性 / 配方数", value: `${d.properties ? d.properties.length : d.property_count ?? 0} 条物性 · ${d.formulas ? d.formulas.length : d.formula_count ?? 0} 个配方` },
          { label: "版本 / 状态", value: `v${d.version_no ?? 1} · ${d.status_label || d.status}` },
          { label: "最近更新", value: fmtDateTime(d.updated_at) }
        ]
      }
    )), (d.properties || []).length ? /* @__PURE__ */ h(Card, { title: `物性列表（${d.properties.length}）`, actions: /* @__PURE__ */ h("a", { className: "xs-btn xs-btn--ghost xs-btn--compact", href: `#/master-data?tab=property&product=${encodeURIComponent(d.id)}`, onClick: onClose }, "在物性表标签查看 ", /* @__PURE__ */ h(Icon, { name: "arrowRight", size: 13 })) }, /* @__PURE__ */ h(TableWrap, { label: "产品物性列表" }, /* @__PURE__ */ h("thead", null, /* @__PURE__ */ h("tr", null, /* @__PURE__ */ h(Th, null, "物性"), /* @__PURE__ */ h(Th, null, "数值"), /* @__PURE__ */ h(Th, null, "测试标准"), /* @__PURE__ */ h(Th, null, "条件"), /* @__PURE__ */ h(Th, null, "状态"))), /* @__PURE__ */ h("tbody", null, d.properties.map((p) => /* @__PURE__ */ h("tr", { key: p.id }, /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("div", { className: "xs-strong" }, p.property_name || p.property_label || p.property_code), /* @__PURE__ */ h("div", { className: "xs-small xs-muted xs-mono" }, p.property_code)), /* @__PURE__ */ h("td", null, p.value_num !== null && p.value_num !== void 0 && p.value_num !== "" ? `${valueLabel(p.value_num)} ${p.unit || ""}` : p.value_text || "—", p.value_type_label ? /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, p.value_type_label) : null), /* @__PURE__ */ h("td", null, p.test_standard || "—"), /* @__PURE__ */ h("td", { className: "xs-small" }, conditionText2(p.condition)), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h(StatusBadge, { map: MD_STATUS, status: p.status, fallback: p.status_label }))))))) : /* @__PURE__ */ h(Card, { title: "物性列表" }, /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "该产品暂无物性值；可通过导入物性表或新增物性记录补充。")), (d.formulas || []).length ? /* @__PURE__ */ h(Card, { title: `配方列表（${d.formulas.length}）`, actions: /* @__PURE__ */ h("a", { className: "xs-btn xs-btn--ghost xs-btn--compact", href: `#/master-data?tab=formula&product=${encodeURIComponent(d.id)}` }, "在配方库标签查看 ", /* @__PURE__ */ h(Icon, { name: "arrowRight", size: 13 })) }, /* @__PURE__ */ h("div", { className: "xs-list" }, d.formulas.map((f) => /* @__PURE__ */ h("div", { className: "xs-list__item", key: f.id }, /* @__PURE__ */ h("div", { className: "xs-list__main" }, /* @__PURE__ */ h("div", { className: "xs-list__title" }, f.formula_code, " · v", f.version_no, " ", /* @__PURE__ */ h("span", { className: "xs-muted" }, f.name || "")), /* @__PURE__ */ h("div", { className: "xs-list__meta" }, /* @__PURE__ */ h(StatusBadge, { map: MD_STATUS, status: f.status, fallback: f.status_label }), /* @__PURE__ */ h("span", null, "合计 ", f.total_pct !== void 0 && f.total_pct !== null ? `${Number(f.total_pct).toFixed(3)}%` : "—"), /* @__PURE__ */ h("span", null, f.component_count ?? 0, " 个组分"))))))) : /* @__PURE__ */ h(Card, { title: "配方列表" }, /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "该产品暂无配方版本；配方需严格校验质量分数合计、基体锁定与禁用物质。")), (d.process_windows || []).length ? /* @__PURE__ */ h(Card, { title: `工艺窗口（${d.process_windows.length}）` }, /* @__PURE__ */ h("div", { className: "xs-list" }, d.process_windows.map((g) => /* @__PURE__ */ h("div", { className: "xs-list__item", key: g.id || g.window_group_id }, /* @__PURE__ */ h("div", { className: "xs-list__main" }, /* @__PURE__ */ h("div", { className: "xs-list__title" }, g.basis_formula_ref || g.window_group_id || "工艺窗口"), /* @__PURE__ */ h("div", { className: "xs-list__meta" }, /* @__PURE__ */ h(StatusBadge, { map: MD_STATUS, status: g.status, fallback: g.status_label }), /* @__PURE__ */ h("span", null, (g.stages || []).join(" / ") || g.stage || "—"), /* @__PURE__ */ h("span", null, g.param_count ?? (g.params || []).length, " 个参数"), /* @__PURE__ */ h("span", null, "v", g.version_no ?? 1))))))) : null) : null, kind === "property" ? /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(Card, { title: "物性五元组与条件" }, /* @__PURE__ */ h(
      DetailList,
      {
        columns: 2,
        items: [
          { label: "物性名称", value: `${d.property_name || d.property_label || ""}（${d.property_code || ""}）` },
          { label: "数值", value: d.value_num !== null && d.value_num !== void 0 && d.value_num !== "" ? `${valueLabel(d.value_num)} ${d.unit || ""}` : d.value_text || "—" },
          { label: "单位", value: d.unit || "—" },
          { label: "值类型", value: d.value_type_label || d.value_type || "—" },
          { label: "测试标准", value: d.test_standard || "—" },
          { label: "测试条件", value: conditionText2(d.condition), wide: true },
          { label: "试样/取向", value: `${d.specimen || "—"} / ${d.orientation || "—"}` },
          { label: "条件签名", value: /* @__PURE__ */ h("span", { className: "xs-mono" }, d.condition_signature || "—") },
          { label: "有效期至", value: d.valid_until || "—" },
          { label: "来源资产", value: d.source_asset_id || "—" },
          { label: "修订号", value: d.revision !== void 0 && d.revision !== null ? `r${d.revision}` : "—" },
          { label: "最近更新", value: fmtDateTime(d.updated_at) }
        ]
      }
    ), /* @__PURE__ */ h("div", { className: "xs-small xs-muted", style: { marginTop: 8 } }, "物性按“产品 + 物性 + 条件 + 方法 + 值/单位/类型”五元组比较；典型值/保证值/实测值区分展示，不得无厚度单值给阻燃结论，热老化必须带完整条件。")), /* @__PURE__ */ h(Card, { title: "所属产品" }, /* @__PURE__ */ h(
      DetailList,
      {
        columns: 2,
        items: [
          { label: "牌号", value: d.product_grade_code || "—" },
          { label: "产品名称", value: d.product_name || "—" },
          { label: "供应商", value: d.product_supplier || "—" },
          { label: "聚合物", value: d.polymer_code || "—" }
        ]
      }
    ), d.product_id ? /* @__PURE__ */ h("div", { style: { marginTop: 8 } }, /* @__PURE__ */ h("a", { className: "xs-btn xs-btn--ghost xs-btn--compact", href: `#/master-data?tab=products&product=${encodeURIComponent(d.product_id)}` }, "查看产品 ", /* @__PURE__ */ h(Icon, { name: "arrowRight", size: 13 }))) : null)) : null, kind === "formula" ? /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(Card, { title: "配方头" }, /* @__PURE__ */ h(
      DetailList,
      {
        columns: 2,
        items: [
          { label: "配方编码", value: d.formula_code },
          { label: "版本", value: `v${d.version_no}` },
          { label: "名称", value: d.name || "—" },
          { label: "用途", value: d.purpose || "—" },
          { label: "产品", value: `${d.product_name || "—"}${d.product_grade_code ? `（${d.product_grade_code}）` : ""}` },
          { label: "基体聚合物", value: d.base_polymer_code || "—" },
          { label: "来源 / 保密", value: `${d.source || "—"} / ${d.confidentiality || "—"}` },
          { label: "有效期", value: `${d.valid_from || "—"} ~ ${d.valid_to || "长期"}` },
          { label: "批准人 / 时间", value: `${d.approved_by || "—"}${d.approved_at ? ` · ${fmtDateTime(d.approved_at)}` : ""}` },
          { label: "最近更新", value: fmtDateTime(d.updated_at) }
        ]
      }
    )), /* @__PURE__ */ h(Card, { title: `组分表（质量分数合计）` }, (d.components || []).length ? /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h("div", { className: "xs-row", style: { marginBottom: 8 } }, /* @__PURE__ */ h(Badge, { tone: d.total_pct !== null && d.total_pct !== void 0 && Math.abs(Number(d.total_pct) - 100) <= 0.1001 ? "success" : "danger" }, "合计 ", d.total_pct !== null && d.total_pct !== void 0 ? `${Number(d.total_pct).toFixed(3)}%` : "—"), /* @__PURE__ */ h("span", { className: "xs-small xs-muted" }, "容差 ±0.1 个百分点；至少 1 个基体组分且与 base_polymer_code 一致；已发布配方不可原地修改。")), /* @__PURE__ */ h(TableWrap, { label: "配方组分" }, /* @__PURE__ */ h("thead", null, /* @__PURE__ */ h("tr", null, /* @__PURE__ */ h(Th, null, "组分"), /* @__PURE__ */ h(Th, null, "角色"), /* @__PURE__ */ h(Th, null, "质量分数 %"), /* @__PURE__ */ h(Th, null, "范围"), /* @__PURE__ */ h(Th, null, "单位成本"), /* @__PURE__ */ h(Th, null, "证据/来源"))), /* @__PURE__ */ h("tbody", null, (d.components || []).map((c) => /* @__PURE__ */ h("tr", { key: c.id }, /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("div", { className: "xs-strong" }, c.component_name || c.component_code || "—"), /* @__PURE__ */ h("div", { className: "xs-small xs-muted xs-mono" }, c.component_code, c.add_stage ? ` · ${c.add_stage}` : "")), /* @__PURE__ */ h("td", null, ROLE_MAP[c.role] || c.role || "—"), /* @__PURE__ */ h("td", { className: "xs-table__num" }, c.mass_pct === null || c.mass_pct === void 0 ? /* @__PURE__ */ h("span", { className: "xs-mask" }, "•••") : `${valueLabel(c.mass_pct)}%`), /* @__PURE__ */ h("td", { className: "xs-table__num" }, c.min_pct === null || c.min_pct === void 0 ? "—" : valueLabel(c.min_pct), " ~ ", c.max_pct === null || c.max_pct === void 0 ? "—" : valueLabel(c.max_pct)), /* @__PURE__ */ h("td", { className: "xs-table__num" }, c.unit_cost_per_kg === null || c.unit_cost_per_kg === void 0 ? "—" : `${valueLabel(c.unit_cost_per_kg)} ${c.price_currency || ""}`), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("span", { className: "xs-small" }, c.evidence_asset_id ? `资产 ${c.evidence_asset_id}` : c.source || "—"), c.notes ? /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, c.notes) : null))))), d.masked || (d.components || []).some((c) => c.mass_pct === null) ? /* @__PURE__ */ h("div", { style: { marginTop: 8 } }, /* @__PURE__ */ h(Notice, { tone: "warning", title: "字段级掩码" }, "“•••”表示当前账号无权查看该比例/成本（或数据被掩码）。掩码值不参与客户端合计判断；已发布配方的真实合计由服务端校验。")) : null) : /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "暂无组分数据。配方草稿需包含至少一个组分并满足质量分数合计 100%±0.1。"))) : null, kind === "process" ? /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(Card, { title: "工艺窗口组" }, /* @__PURE__ */ h(
      DetailList,
      {
        columns: 2,
        items: [
          { label: "窗口组 ID", value: /* @__PURE__ */ h("span", { className: "xs-mono" }, d.window_group_id || d.id) },
          { label: "依据配方", value: d.basis_formula_ref || "—" },
          { label: "产品", value: `${d.product_name || "—"}${d.product_grade_code ? `（${d.product_grade_code}）` : ""}` },
          { label: "阶段", value: (d.stages || []).join(" / ") || d.stage || "—" },
          { label: "版本", value: `v${d.version_no ?? 1}` },
          { label: "状态", value: /* @__PURE__ */ h(StatusBadge, { map: MD_STATUS, status: d.status, fallback: d.status_label }) },
          { label: "参数数量", value: `${d.param_count ?? (d.params || []).length}` },
          { label: "最近更新", value: fmtDateTime(d.updated_at) }
        ]
      }
    )), /* @__PURE__ */ h(Card, { title: `参数表（${(d.params || []).length}）` }, (d.params || []).length ? /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(TableWrap, { label: "工艺窗口参数" }, /* @__PURE__ */ h("thead", null, /* @__PURE__ */ h("tr", null, /* @__PURE__ */ h(Th, null, "阶段"), /* @__PURE__ */ h(Th, null, "参数"), /* @__PURE__ */ h(Th, null, "最小"), /* @__PURE__ */ h(Th, null, "典型"), /* @__PURE__ */ h(Th, null, "最大"), /* @__PURE__ */ h(Th, null, "单位"), /* @__PURE__ */ h(Th, null, "条件 / 风险"))), /* @__PURE__ */ h("tbody", null, (d.params || []).map((p) => /* @__PURE__ */ h("tr", { key: p.id }, /* @__PURE__ */ h("td", null, p.stage || "—"), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("div", { className: "xs-strong" }, p.param_name || p.param_code), /* @__PURE__ */ h("div", { className: "xs-small xs-muted xs-mono" }, p.param_code)), /* @__PURE__ */ h("td", { className: "xs-table__num" }, p.min_val === null || p.min_val === void 0 ? "—" : valueLabel(p.min_val)), /* @__PURE__ */ h("td", { className: "xs-table__num" }, p.typ_val === null || p.typ_val === void 0 ? "—" : valueLabel(p.typ_val)), /* @__PURE__ */ h("td", { className: "xs-table__num" }, p.max_val === null || p.max_val === void 0 ? "—" : valueLabel(p.max_val)), /* @__PURE__ */ h("td", null, p.unit || "—"), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("div", { className: "xs-small" }, conditionText2(p.condition)), p.risk_notes ? /* @__PURE__ */ h("div", { className: "xs-small", style: { color: "var(--xs-color-warning)" } }, "风险：", p.risk_notes) : null))))), /* @__PURE__ */ h("div", { className: "xs-small xs-muted", style: { marginTop: 8 } }, "上下界必须满足 min ≤ typ ≤ max；来源与风险提示随参数保留。工艺窗口需工艺工程师确认后用于试模。")) : /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "暂无参数数据。"))) : null, /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "记录 ID ", /* @__PURE__ */ h("span", { className: "xs-mono" }, d.id || d.window_group_id), " · 更新于 ", fmtDateTime(d.updated_at), " · 写操作记录操作人、版本与审计；已发布内容不可原地修改。")) : null
  );
}
function PatentDrawer({ id, open, ctx, onClose }) {
  const res = useResource(() => id ? api.knowledgeAsset(id) : Promise.resolve(null), [id, ctx.pageNonce]);
  const a = res.data || null;
  return /* @__PURE__ */ h(
    Drawer,
    {
      open,
      title: a ? a.title || a.asset_key || "专利/标准详情" : "专利/标准详情",
      subtitle: a ? `${a.asset_type_label || ASSET_TYPES[a.asset_type] || a.asset_type} · v${a.version_no || 1}` : "",
      size: "md",
      icon: "book",
      onClose,
      footer: /* @__PURE__ */ h(Fragment, null, a ? /* @__PURE__ */ h("a", { className: "xs-btn xs-btn--secondary xs-btn--compact", href: `#/knowledge?tab=documents&q=${encodeURIComponent(a.asset_key || a.title || "")}`, onClick: onClose }, "前往知识库查看审核与版本") : null, /* @__PURE__ */ h(Button, { onClick: onClose }, "关闭"))
    },
    res.loading && !a ? /* @__PURE__ */ h(LoadingBlock, { label: "正在加载详情", rows: 4 }) : res.error && !a ? /* @__PURE__ */ h(ErrorState, { error: res.error, title: "详情加载失败", onRetry: res.reload }) : a ? /* @__PURE__ */ h("div", { className: "xs-stack xs-stack--sm" }, /* @__PURE__ */ h(Notice, { tone: "info" }, "专利/标准/文献为知识资产，本条仅只读展示；审核、发布、退役与版本回滚请在知识库管理中进行。"), /* @__PURE__ */ h("div", { className: "xs-row" }, /* @__PURE__ */ h(StatusBadge, { map: KA_STATUS, status: a.status, fallback: a.status_label }), /* @__PURE__ */ h(Badge, { tone: "neutral" }, "v", a.version_no || 1), /* @__PURE__ */ h(Badge, { tone: "neutral" }, a.classification_label || a.classification || "—"), a.is_retrievable ? /* @__PURE__ */ h(Badge, { tone: "success" }, "可检索") : /* @__PURE__ */ h(Badge, { tone: "neutral" }, "未进入检索")), /* @__PURE__ */ h(
      DetailList,
      {
        columns: 2,
        items: [
          { label: "资产编号", value: a.asset_key || "—" },
          { label: "类型", value: a.asset_type_label || ASSET_TYPES[a.asset_type] || a.asset_type },
          { label: "标题", value: a.title },
          { label: "许可", value: a.license || "—" },
          { label: "来源 URL", value: a.source_url && /^https?:\/\//i.test(String(a.source_url)) ? /* @__PURE__ */ h("a", { href: a.source_url, target: "_blank", rel: "noopener noreferrer" }, a.source_url) : a.source_url || "—", wide: true },
          { label: "生效 / 失效", value: `${a.valid_from || "—"} ~ ${a.valid_to || "长期"}` },
          { label: "上传人", value: a.uploaded_by_name || "—" },
          { label: "更新时间", value: fmtDateTime(a.updated_at || a.created_at) },
          { label: "标签", value: (a.tags || []).join("、") || "—", wide: true }
        ]
      }
    ), (a.chunks || []).length ? /* @__PURE__ */ h("div", null, /* @__PURE__ */ h("div", { className: "xs-subsection__title" }, "片段预览（", a.chunks.length, "）"), /* @__PURE__ */ h("div", { style: { maxHeight: 360, overflowY: "auto" } }, a.chunks.slice(0, 8).map((c) => /* @__PURE__ */ h("div", { className: "xs-chunk", key: c.id || c.chunk_no }, /* @__PURE__ */ h("div", { className: "xs-chunk__meta" }, /* @__PURE__ */ h("span", null, "#", c.chunk_no), /* @__PURE__ */ h("span", null, "locator：", c.locator || "—")), /* @__PURE__ */ h("div", { className: "xs-chunk__text" }, c.text)))), a.chunks.length > 8 ? /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "仅预览前 8 段；完整片段请前往知识库详情。") : null) : /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "暂无片段（未解析或解析失败）。")) : null
  );
}
function ProductDraftModal({ open, ctx, onClose, onDone }) {
  const [form, setForm] = (0, import_react13.useState)({ grade_code: "", name: "", supplier: "", polymer_code: "", material_category: "工程塑料", color: "", cost_min: "", cost_max: "", features: "", application_tags: "", process_methods: "", compliance: "" });
  const [busy, setBusy] = (0, import_react13.useState)(false);
  const [error, setError] = (0, import_react13.useState)(null);
  (0, import_react13.useEffect)(() => {
    if (open) {
      setForm({ grade_code: "", name: "", supplier: "", polymer_code: "", material_category: "工程塑料", color: "", cost_min: "", cost_max: "", features: "", application_tags: "", process_methods: "", compliance: "" });
      setError(null);
      setBusy(false);
    }
  }, [open]);
  const submit = async () => {
    if (busy) return;
    const errs = [];
    if (!form.grade_code.trim()) errs.push("牌号必填");
    if (!form.name.trim()) errs.push("产品名称必填");
    if (!form.supplier.trim()) errs.push("供应商必填");
    if (!form.polymer_code.trim()) errs.push("聚合物代码必填（如 PA66）");
    if (errs.length) {
      setError({ _local: true, message: errs.join("；") });
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const payload = {
        grade_code: form.grade_code.trim(),
        name: form.name.trim(),
        supplier: form.supplier.trim(),
        polymer_code: form.polymer_code.trim(),
        material_category: form.material_category.trim() || "工程塑料",
        color: form.color.trim(),
        cost_min: form.cost_min === "" ? null : Number(form.cost_min),
        cost_max: form.cost_max === "" ? null : Number(form.cost_max),
        features: form.features.split(/[,，、;；]+/).map((x) => x.trim()).filter(Boolean),
        application_tags: form.application_tags.split(/[,，、;；]+/).map((x) => x.trim()).filter(Boolean),
        process_methods: form.process_methods.split(/[,，、;；]+/).map((x) => x.trim()).filter(Boolean),
        compliance: form.compliance.split(/[,，、;；]+/).map((x) => x.trim()).filter(Boolean),
        cost_currency: "CNY",
        cost_basis: "手工录入（非报价）"
      };
      const res = await api.mdCreate("products", payload);
      ctx.toast("success", `产品草稿已创建：${res.name || payload.name}`);
      onDone(res || {});
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };
  return /* @__PURE__ */ h(
    Modal,
    {
      open,
      title: "新增产品草稿",
      subtitle: "仅创建草稿（draft），需提交审核 → 审核通过 → 发布后才参与正式匹配",
      size: "wide",
      icon: "database",
      onClose: () => !busy && onClose(),
      dirty: !busy && !!(form.grade_code || form.name || form.supplier),
      footer: /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(Button, { onClick: onClose, disabled: busy }, "取消"), /* @__PURE__ */ h(Button, { variant: "primary", icon: "check", loading: busy, disabled: busy, onClick: submit }, "创建草稿"))
    },
    /* @__PURE__ */ h("div", { className: "xs-stack xs-stack--sm" }, /* @__PURE__ */ h(Notice, { tone: "info" }, "导入仍是主路径；手工表单适用于少量补录。完整字段（增强、形状、成本口径等）可在导入模板中维护。"), /* @__PURE__ */ h("div", { className: "xs-form-grid" }, /* @__PURE__ */ h(Field, { label: "牌号", htmlFor: "xs-pd-grade", required: true }, /* @__PURE__ */ h(Input, { id: "xs-pd-grade", value: form.grade_code, onChange: (e) => setForm((f) => ({ ...f, grade_code: e.target.value })), placeholder: "例如 PA66-GF30-FR", autoFocus: true, "data-autofocus": "true" })), /* @__PURE__ */ h(Field, { label: "产品名称", htmlFor: "xs-pd-name", required: true }, /* @__PURE__ */ h(Input, { id: "xs-pd-name", value: form.name, onChange: (e) => setForm((f) => ({ ...f, name: e.target.value })), placeholder: "例如 无卤阻燃增强尼龙 66" })), /* @__PURE__ */ h(Field, { label: "供应商", htmlFor: "xs-pd-supplier", required: true }, /* @__PURE__ */ h(Input, { id: "xs-pd-supplier", value: form.supplier, onChange: (e) => setForm((f) => ({ ...f, supplier: e.target.value })) })), /* @__PURE__ */ h(Field, { label: "聚合物代码", htmlFor: "xs-pd-polymer", required: true, hint: "如 PA66、ABS、PC/ABS" }, /* @__PURE__ */ h(Input, { id: "xs-pd-polymer", value: form.polymer_code, onChange: (e) => setForm((f) => ({ ...f, polymer_code: e.target.value })) })), /* @__PURE__ */ h(Field, { label: "材料类别", htmlFor: "xs-pd-cat" }, /* @__PURE__ */ h(Input, { id: "xs-pd-cat", value: form.material_category, onChange: (e) => setForm((f) => ({ ...f, material_category: e.target.value })) })), /* @__PURE__ */ h(Field, { label: "颜色", htmlFor: "xs-pd-color" }, /* @__PURE__ */ h(Input, { id: "xs-pd-color", value: form.color, onChange: (e) => setForm((f) => ({ ...f, color: e.target.value })) })), /* @__PURE__ */ h(Field, { label: "成本下限（CNY/kg，可选）", htmlFor: "xs-pd-costmin" }, /* @__PURE__ */ h(Input, { id: "xs-pd-costmin", type: "number", min: "0", step: "0.01", value: form.cost_min, onChange: (e) => setForm((f) => ({ ...f, cost_min: e.target.value })) })), /* @__PURE__ */ h(Field, { label: "成本上限（CNY/kg，可选）", htmlFor: "xs-pd-costmax" }, /* @__PURE__ */ h(Input, { id: "xs-pd-costmax", type: "number", min: "0", step: "0.01", value: form.cost_max, onChange: (e) => setForm((f) => ({ ...f, cost_max: e.target.value })) })), /* @__PURE__ */ h(Field, { label: "特性（逗号分隔）", htmlFor: "xs-pd-features" }, /* @__PURE__ */ h(Input, { id: "xs-pd-features", value: form.features, onChange: (e) => setForm((f) => ({ ...f, features: e.target.value })), placeholder: "无卤阻燃, 高流动, 耐热" })), /* @__PURE__ */ h(Field, { label: "应用（逗号分隔）", htmlFor: "xs-pd-apps" }, /* @__PURE__ */ h(Input, { id: "xs-pd-apps", value: form.application_tags, onChange: (e) => setForm((f) => ({ ...f, application_tags: e.target.value })), placeholder: "家电, 汽车结构件" })), /* @__PURE__ */ h(Field, { label: "工艺方法（逗号分隔）", htmlFor: "xs-pd-process" }, /* @__PURE__ */ h(Input, { id: "xs-pd-process", value: form.process_methods, onChange: (e) => setForm((f) => ({ ...f, process_methods: e.target.value })), placeholder: "注塑" })), /* @__PURE__ */ h(Field, { label: "合规（逗号分隔）", htmlFor: "xs-pd-compliance" }, /* @__PURE__ */ h(Input, { id: "xs-pd-compliance", value: form.compliance, onChange: (e) => setForm((f) => ({ ...f, compliance: e.target.value })), placeholder: "RoHS, REACH, 无卤" }))), error && error._local ? /* @__PURE__ */ h(Notice, { tone: "warning" }, error.message) : null, error && !error._local ? /* @__PURE__ */ h(Notice, { tone: "danger", title: "创建失败" }, errorText(error), errorMeta(error) ? /* @__PURE__ */ h("div", { className: "xs-small xs-mono" }, errorMeta(error)) : null) : null)
  );
}
function MasterDataPage({ ctx }) {
  const defaults = (0, import_react13.useMemo)(() => ({ tab: "products", q: "", status: "", page: 1, page_size: 20, import: "", job: "", product: "", view: "" }), []);
  const [query, setQuery] = useQueryParams(defaults, ctx.route, "/master-data");
  const tab = normalizeTab(query.tab);
  const tabConf = TAB_BY_ID[tab] || TABS[0];
  const propertyView = tab === "property" ? query.view === "records" ? "records" : "datasheet" : "";
  const propertyReading = propertyView === "datasheet";
  const [qText, setQText] = (0, import_react13.useState)(query.q || "");
  const [detail, setDetail] = (0, import_react13.useState)(null);
  const [action, setAction] = (0, import_react13.useState)(null);
  const [wizard, setWizard] = (0, import_react13.useState)(null);
  const [wizardKey, setWizardKey] = (0, import_react13.useState)(0);
  const [activeJob, setActiveJob] = (0, import_react13.useState)(null);
  const [productModal, setProductModal] = (0, import_react13.useState)(false);
  const [detailRefresh, setDetailRefresh] = (0, import_react13.useState)(0);
  const [datasheetRefresh, setDatasheetRefresh] = (0, import_react13.useState)(0);
  const lastDatasheetRef = (0, import_react13.useRef)("");
  const wizardOpenRef = (0, import_react13.useRef)(false);
  wizardOpenRef.current = !!wizard;
  const resumedRef = (0, import_react13.useRef)(false);
  const canImport = ctx.can("imports.write") || ctx.can("master_data.write");
  const canReadImports = ctx.can("imports.read");
  const canWriteMd = ctx.can("master_data.write");
  (0, import_react13.useEffect)(() => {
    setQText(query.q || "");
  }, [query.q]);
  const listRes = useResource(async () => {
    if (propertyReading) return { items: [], total: 0 };
    if (tab === "patents") {
      return api.knowledgeAssets({ asset_type: "patent,standard,literature", q: query.q || void 0, status: query.status || void 0, page: query.page, page_size: query.page_size, tab: "all" });
    }
    return api.mdList(tabConf.resource, {
      // 助手/深链可能以 product=<牌号或关键词> 打开产品库；产品库把它当作关键词检索。
      q: query.q || (tab === "products" && query.product ? query.product : void 0) || void 0,
      status: query.status || void 0,
      product_id: tab !== "products" && query.product ? query.product : void 0,
      page: query.page,
      page_size: query.page_size
    });
  }, [tab, propertyReading, query.q, query.status, query.page, query.page_size, query.product, ctx.pageNonce]);
  const items = listOf(listRes.data);
  const total = totalOf(listRes.data, items);
  const loading = listRes.loading && !listRes.data;
  const recentRes = useResource(() => canReadImports ? api.imports({ page_size: 10 }) : Promise.resolve({ items: [] }), [ctx.pageNonce, canReadImports]);
  const recentJobs = listOf(recentRes.data);
  const wantImport = ctx.route.query.import === "1";
  (0, import_react13.useEffect)(() => {
    if (!wantImport) return;
    if (canImport) {
      setWizard({ kind: tabConf.importKind, resumeJobId: "" });
      setWizardKey((n) => n + 1);
    } else {
      ctx.toast("warning", "当前角色无导入权限（需要 imports.write / master_data.write）");
    }
    setQuery({ import: "" }, { resetPage: false });
  }, [wantImport]);
  (0, import_react13.useEffect)(() => {
    const jid = ctx.route.query.job;
    if (!jid || wizardOpenRef.current || !canReadImports) return;
    setWizard({ kind: tabConf.importKind, resumeJobId: jid });
    setWizardKey((n) => n + 1);
  }, [ctx.route.query.job]);
  (0, import_react13.useEffect)(() => {
    if (resumedRef.current) return;
    resumedRef.current = true;
    if (!canReadImports || ctx.route.query.job || ctx.route.query.import) return;
    const saved = readLS3("xiaosu.importJob", null);
    if (saved && saved.id && JOB_POLL.includes(saved.status)) {
      setQuery({ job: saved.id }, { resetPage: false });
    }
  }, []);
  const reloadAll = () => {
    listRes.reload();
    recentRes.reload();
    setDatasheetRefresh((n) => n + 1);
  };
  const switchTab = (next) => {
    if (tab === "property" && next !== "property") lastDatasheetRef.current = "";
    setQuery({ tab: next, q: "", status: "", page: 1, product: "", view: "" });
    setQText("");
  };
  const applySearch = () => setQuery({ q: qText.trim(), page: 1, product: tab === "products" ? "" : query.product });
  const resetFilters = () => {
    setQText("");
    setQuery({ q: "", status: "", page: 1, product: "" });
  };
  const onDatasheetSelect = (id, opts = {}) => {
    lastDatasheetRef.current = id || "";
    if (opts.sync === false) return;
    setQuery({ product: id || "" }, { replace: !!opts.replace, resetPage: false });
  };
  const switchPropertyView = (next) => {
    if (next === "records") {
      setQuery({ view: "records", q: "", status: "", page: 1, product: "" });
      return;
    }
    setQuery({ view: "", q: "", status: "", page: 1, product: lastDatasheetRef.current || "" });
  };
  const onJob = (jobId, jobDetail) => {
    setActiveJob(jobDetail || { id: jobId, status: "queued" });
    writeLS3("xiaosu.importJob", { id: jobId, ts: Date.now(), status: jobDetail && jobDetail.status || "queued" });
    if (ctx.route.query.job !== jobId) setQuery({ job: jobId }, { resetPage: false });
  };
  const onJobComplete = (d) => {
    setActiveJob(d || null);
    writeLS3("xiaosu.importJob", null);
    if (ctx.route.query.job) setQuery({ job: "" }, { resetPage: false });
    reloadAll();
  };
  const closeWizard = () => {
    const running = activeJob && JOB_POLL.includes(activeJob.status);
    setWizard(null);
    if (running) {
      writeLS3("xiaosu.importJob", { id: activeJob.id, ts: Date.now(), status: activeJob.status });
      if (activeJob.id && ctx.route.query.job !== activeJob.id) setQuery({ job: activeJob.id }, { resetPage: false });
      ctx.toast("info", `后台导入任务 ${activeJob.id} 继续运行；可从页面提示或“最近导入任务”恢复查看`);
    } else {
      writeLS3("xiaosu.importJob", null);
      if (ctx.route.query.job) setQuery({ job: "" }, { resetPage: false });
      if (activeJob) reloadAll();
    }
  };
  const statusOptions = tab === "patents" ? KA_STATUS_OPTIONS : MD_STATUS_OPTIONS;
  const hasFilters = !!(query.q || query.status || query.product);
  const pendingJob = activeJob && JOB_POLL.includes(activeJob.status) ? activeJob : !wizard ? readLS3("xiaosu.importJob", null) : null;
  const rowActions = (item, kind2) => deriveActions(item, kind2, ctx);
  const quickAction = (act, item) => {
    const target = {
      resource: tabConf.resource,
      id: kind === "process" ? item.window_group_id || item.id : item.id,
      title: kind === "products" ? `${item.name || ""}（${item.grade_code || ""}）` : kind === "formula" ? `${item.formula_code} v${item.version_no}` : item.property_name || item.property_code || item.id,
      status: item.status,
      status_label: item.status_label
    };
    setAction({ action: act, target, ref: { kind: tab, id: target.id } });
  };
  const kind = tab;
  return /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(
    PageHeader,
    {
      eyebrow: "基础资料",
      title: "基础资料",
      description: "产品、物性、配方与工艺窗口的结构化主数据：草稿 → 审核 → 发布；批量导入先预检后提交，合规通过的行仅入草稿/待审。",
      actions: /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(Button, { icon: "refresh", onClick: reloadAll }, "刷新"), canImport ? /* @__PURE__ */ h(
        Button,
        {
          variant: "primary",
          icon: "upload",
          onClick: () => {
            setWizard({ kind: tabConf.importKind, resumeJobId: "" });
            setWizardKey((n) => n + 1);
          }
        },
        "导入数据"
      ) : /* @__PURE__ */ h(Badge, { tone: "neutral", icon: "lock" }, "当前角色只读 · 无导入权限"))
    }
  ), pendingJob ? /* @__PURE__ */ h("div", { style: { marginBottom: 12 } }, /* @__PURE__ */ h(
    Notice,
    {
      tone: "warning",
      title: "有导入任务在后台运行",
      action: /* @__PURE__ */ h(
        Button,
        {
          size: "sm",
          icon: "arrowRight",
          onClick: () => {
            setWizard({ kind: pendingJob.kind || tabConf.importKind, resumeJobId: pendingJob.id });
            setWizardKey((n) => n + 1);
            if (ctx.route.query.job !== pendingJob.id) setQuery({ job: pendingJob.id }, { resetPage: false });
          }
        },
        "恢复查看任务 ",
        pendingJob.id
      )
    },
    "关闭导入窗口不会取消任务；可随时恢复查看进度、暂停/取消或下载回执。"
  )) : null, /* @__PURE__ */ h(Tabs, { tabs: TABS.map((t) => ({ id: t.id, label: t.label, icon: t.icon })), active: tab, onChange: switchTab, label: "基础资料标签" }), tab === "property" ? /* @__PURE__ */ h("div", { className: "xs-datasheet-views", role: "group", "aria-label": "物性表视图切换" }, /* @__PURE__ */ h("div", { className: "xs-datasheet-views__group" }, /* @__PURE__ */ h(
    "button",
    {
      type: "button",
      className: cx("xs-datasheet-views__btn", propertyReading ? "xs-datasheet-views__btn--active" : ""),
      "aria-pressed": propertyReading ? "true" : "false",
      onClick: () => switchPropertyView("datasheet")
    },
    "物性表"
  ), /* @__PURE__ */ h(
    "button",
    {
      type: "button",
      className: cx("xs-datasheet-views__btn", !propertyReading ? "xs-datasheet-views__btn--active" : ""),
      "aria-pressed": !propertyReading ? "true" : "false",
      onClick: () => switchPropertyView("records")
    },
    "物性记录"
  )), /* @__PURE__ */ h("span", { className: "xs-small xs-muted" }, propertyReading ? "按产品查看已发布且有效的物性；目录可搜索，阅读视图不展示草稿、待审、已过期或已退役数据。" : "记录管理：关键词/状态筛选、分页、查看详情、按权限编辑/退役，以及页头“导入数据”。")) : null, tab === "patents" ? /* @__PURE__ */ h("div", { style: { marginBottom: 12 } }, /* @__PURE__ */ h(Notice, { tone: "info", title: "专利与标准（含技术文献）" }, "该标签以只读方式展示知识资产中的专利/标准/文献（状态、版本、密级与来源）。审核、发布、退役、版本回滚与全文片段请在 ", /* @__PURE__ */ h("a", { href: "#/knowledge?tab=documents" }, "知识库管理"), " 中操作；此处不重复提供编辑入口，避免绕过知识审核门禁。")) : /* @__PURE__ */ h("div", { className: "xs-small xs-muted", style: { marginBottom: 8 } }, tab === "products" ? "产品库：牌号、供应商、聚合物、增强/颜色、应用、工艺、合规与成本区间；参考图为示意。" : tab === "property" ? propertyReading ? "物性表：按产品查看已发布且有效的物性数据；数值/文字值 + 单位 + 测试标准 + 条件 + 值类型，典型值不等同保证值。" : "物性记录：保留原记录管理列表；数值/文字值 + 单位 + 测试标准 + 条件 + 值类型，按五元组比较，典型值不等同保证值。" : tab === "formula" ? "配方库：质量分数合计 100%±0.1、基体锁定、禁用物质拦截；非授权角色看到比例/成本掩码 “•••”。" : "工艺说明：按阶段分组的参数窗口（min ≤ typ ≤ max）、条件与风险；需工艺工程师确认。"), propertyReading ? /* @__PURE__ */ h(
    PropertyDatasheet,
    {
      productId: query.product || "",
      refreshKey: datasheetRefresh,
      onSelect: onDatasheetSelect,
      onShowRecords: () => switchPropertyView("records")
    }
  ) : /* @__PURE__ */ h(Fragment, null, tab === "products" && canWriteMd ? /* @__PURE__ */ h("div", { className: "xs-row", style: { marginBottom: 12 } }, /* @__PURE__ */ h(Button, { icon: "plus", onClick: () => setProductModal(true) }, "新增产品草稿"), /* @__PURE__ */ h("span", { className: "xs-small xs-muted" }, "导入仍是主路径；手工草稿需提交审核并发布后生效。")) : null, hasFilters ? /* @__PURE__ */ h("div", { className: "xs-row", style: { marginBottom: 8 } }, /* @__PURE__ */ h(Badge, { tone: "info", icon: "filter" }, "当前筛选：", query.q ? `关键词“${query.q}”` : tab === "products" && query.product ? `关键词“${query.product}”` : "", query.status ? ` 状态 ${labelOf(Object.fromEntries(Object.entries(tab === "patents" ? KA_STATUS : MD_STATUS).map(([k, v]) => [k, v.label])), query.status, query.status)}` : "", query.product && tab !== "products" ? ` 产品 ${query.product}` : ""), /* @__PURE__ */ h(Button, { size: "sm", variant: "ghost", icon: "close", onClick: resetFilters }, "清除筛选")) : null, /* @__PURE__ */ h("div", { className: "xs-filterbar", role: "search", "aria-label": "筛选基础资料" }, /* @__PURE__ */ h("div", { className: "xs-filterbar__item xs-filterbar__item--grow" }, /* @__PURE__ */ h("label", { htmlFor: "xs-md-q" }, "关键词"), /* @__PURE__ */ h(
    Input,
    {
      id: "xs-md-q",
      type: "search",
      placeholder: tab === "patents" ? "标题 / 编号 / DOI / 正文" : tab === "products" ? "牌号 / 名称 / 供应商 / 聚合物 / 颜色" : tab === "property" ? "物性代码 / 名称 / 测试标准" : tab === "formula" ? "配方编码 / 名称" : "配方编号 / 产品 / 参数",
      value: qText,
      onChange: (e) => setQText(e.target.value),
      onKeyDown: (e) => {
        if (e.key === "Enter") {
          e.preventDefault();
          applySearch();
        }
      }
    }
  )), /* @__PURE__ */ h("div", { className: "xs-filterbar__item" }, /* @__PURE__ */ h("label", { htmlFor: "xs-md-status" }, "状态"), /* @__PURE__ */ h(Select, { id: "xs-md-status", value: query.status || "", onChange: (e) => setQuery({ status: e.target.value, page: 1 }) }, /* @__PURE__ */ h("option", { value: "" }, "全部状态"), statusOptions.map((s) => /* @__PURE__ */ h("option", { key: s, value: s }, (tab === "patents" ? KA_STATUS[s] : MD_STATUS[s]) ? (tab === "patents" ? KA_STATUS[s] : MD_STATUS[s]).label : s)))), /* @__PURE__ */ h("div", { className: "xs-filterbar__actions" }, /* @__PURE__ */ h(Button, { variant: "primary", icon: "search", onClick: applySearch }, "查询"), /* @__PURE__ */ h(Button, { icon: "refresh", onClick: resetFilters, disabled: !hasFilters }, "清除筛选"))), listRes.error && !listRes.data ? /* @__PURE__ */ h(ErrorState, { error: listRes.error, title: "基础资料列表加载失败", onRetry: listRes.reload }) : loading ? /* @__PURE__ */ h(Card, null, /* @__PURE__ */ h(LoadingBlock, { label: "正在加载基础资料", rows: 5 })) : !items.length ? /* @__PURE__ */ h(Card, null, /* @__PURE__ */ h(
    EmptyState2,
    {
      icon: hasFilters ? "search" : tabConf.icon,
      title: hasFilters ? "没有符合条件的记录" : tab === "patents" ? "暂无专利/标准/文献" : `暂无${tabConf.label}数据`,
      description: hasFilters ? "当前筛选组合没有匹配记录；已保留输入，可调整条件或清除筛选。" : tab === "patents" ? "请在知识库上传专利/标准/文献并通过审核发布，或通过导入向导导入后审核。" : `可通过导入数据批量导入；导入后为草稿/待审状态，需审核发布后才用于正式匹配。${canWriteMd && tab === "products" ? "也可以先新增一个产品草稿。" : ""}`,
      action: hasFilters ? /* @__PURE__ */ h(Button, { variant: "primary", icon: "refresh", onClick: resetFilters }, "清除筛选") : canImport ? /* @__PURE__ */ h(Button, { variant: "primary", icon: "upload", onClick: () => {
        setWizard({ kind: tabConf.importKind, resumeJobId: "" });
        setWizardKey((n) => n + 1);
      } }, "导入数据") : null
    }
  )) : /* @__PURE__ */ h("div", null, /* @__PURE__ */ h("div", { className: "xs-row xs-row--between", style: { marginBottom: 8 } }, /* @__PURE__ */ h("span", { className: "xs-filter-count" }, "共 ", total, " 条", tab === "property" ? "物性" : tab === "formula" ? "个配方版本" : tab === "process" ? "个工艺窗口组" : tab === "patents" ? "份资料" : "个产品", " · 第 ", query.page, " / ", Math.max(1, Math.ceil(total / Number(query.page_size || 20))), " 页", tab === "patents" ? " · 只读" : ""), listRes.loading ? /* @__PURE__ */ h("span", { className: "xs-row xs-row--tight xs-small xs-muted", role: "status" }, /* @__PURE__ */ h(Skeleton, { width: 56, height: 10 }), " 更新中…") : null), tab === "products" ? /* @__PURE__ */ h(TableWrap, { label: "产品库" }, /* @__PURE__ */ h("thead", null, /* @__PURE__ */ h("tr", null, /* @__PURE__ */ h(Th, null, "牌号 / 名称"), /* @__PURE__ */ h(Th, null, "供应商 / 聚合物"), /* @__PURE__ */ h(Th, null, "颜色 / 特性"), /* @__PURE__ */ h(Th, null, "成本区间（非报价）"), /* @__PURE__ */ h(Th, null, "物性 / 配方"), /* @__PURE__ */ h(Th, null, "状态 / 版本"), /* @__PURE__ */ h(Th, null, "操作"))), /* @__PURE__ */ h("tbody", null, items.map((p) => {
    const acts = actionLabels(rowActions(p, "products"));
    return /* @__PURE__ */ h("tr", { key: p.id }, /* @__PURE__ */ h("td", { style: { minWidth: 200 } }, /* @__PURE__ */ h("div", { className: "xs-table__cell--strong" }, /* @__PURE__ */ h("button", { type: "button", className: "xs-btn xs-btn--link", onClick: () => setDetail({ kind: "products", id: p.id }) }, p.grade_code || p.name || "产品")), /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, p.name || "—")), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("div", null, p.supplier || "—"), /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, p.polymer_code || "—", " · ", p.material_category || "—")), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("div", null, p.color || "—"), /* @__PURE__ */ h("div", { className: "xs-small xs-muted xs-clamp-1", style: { maxWidth: 160 } }, (p.features || []).join("、") || "—")), /* @__PURE__ */ h("td", { className: "xs-table__num" }, p.cost_masked ? /* @__PURE__ */ h("span", { className: "xs-mask" }, "•••") : fmtCost(p.cost_min, p.cost_max, p.cost_currency)), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("span", { className: "xs-mono" }, p.property_count ?? 0), " 条物性 · ", /* @__PURE__ */ h("span", { className: "xs-mono" }, p.formula_count ?? 0), " 个配方"), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h(StatusBadge, { map: MD_STATUS, status: p.status, fallback: p.status_label }), /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "v", p.version_no ?? 1)), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("div", { className: "xs-inline-actions" }, /* @__PURE__ */ h(Button, { size: "sm", variant: "secondary", icon: "eye", onClick: () => setDetail({ kind: "products", id: p.id }) }, "查看"), acts.slice(0, 2).map((a) => /* @__PURE__ */ h(Button, { key: a, size: "sm", variant: a === "retire" ? "danger-ghost" : a === "approve" || a === "publish" ? "primary" : "secondary", onClick: () => quickAction(a, p) }, ACTION_META2[a].label)))));
  }))) : null, tab === "property" ? /* @__PURE__ */ h(TableWrap, { label: "物性表" }, /* @__PURE__ */ h("thead", null, /* @__PURE__ */ h("tr", null, /* @__PURE__ */ h(Th, null, "物性"), /* @__PURE__ */ h(Th, null, "所属产品"), /* @__PURE__ */ h(Th, null, "数值 / 单位"), /* @__PURE__ */ h(Th, null, "测试标准 / 条件"), /* @__PURE__ */ h(Th, null, "值类型"), /* @__PURE__ */ h(Th, null, "有效期"), /* @__PURE__ */ h(Th, null, "状态"), /* @__PURE__ */ h(Th, null, "操作"))), /* @__PURE__ */ h("tbody", null, items.map((p) => {
    const acts = actionLabels(rowActions(p, "property"));
    return /* @__PURE__ */ h("tr", { key: p.id }, /* @__PURE__ */ h("td", { style: { minWidth: 150 } }, /* @__PURE__ */ h("div", { className: "xs-table__cell--strong" }, /* @__PURE__ */ h("button", { type: "button", className: "xs-btn xs-btn--link", onClick: () => setDetail({ kind: "property", id: p.id }) }, p.property_name || p.property_label || p.property_code)), /* @__PURE__ */ h("div", { className: "xs-small xs-muted xs-mono" }, p.property_code)), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("div", null, p.product_grade_code || "—"), /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, p.product_name || "")), /* @__PURE__ */ h("td", { className: "xs-table__num", style: { textAlign: "left" } }, p.value_num !== null && p.value_num !== void 0 && p.value_num !== "" ? `${valueLabel(p.value_num)} ${p.unit || ""}` : p.value_text || "—"), /* @__PURE__ */ h("td", { style: { minWidth: 150 } }, /* @__PURE__ */ h("div", { className: "xs-small" }, p.test_standard || "—"), /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, conditionText2(p.condition))), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("span", { className: "xs-tag" }, p.value_type_label || p.value_type || "—")), /* @__PURE__ */ h("td", { className: "xs-small" }, p.valid_until || "长期"), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h(StatusBadge, { map: MD_STATUS, status: p.status, fallback: p.status_label }), p.revision !== void 0 && p.revision !== null ? /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "r", p.revision) : null), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("div", { className: "xs-inline-actions" }, /* @__PURE__ */ h(Button, { size: "sm", variant: "secondary", icon: "eye", onClick: () => setDetail({ kind: "property", id: p.id }) }, "查看"), acts.slice(0, 2).map((a) => /* @__PURE__ */ h(Button, { key: a, size: "sm", variant: a === "retire" ? "danger-ghost" : a === "approve" || a === "publish" ? "primary" : "secondary", onClick: () => quickAction(a, p) }, ACTION_META2[a].label)))));
  }))) : null, tab === "formula" ? /* @__PURE__ */ h(TableWrap, { label: "配方库" }, /* @__PURE__ */ h("thead", null, /* @__PURE__ */ h("tr", null, /* @__PURE__ */ h(Th, null, "配方"), /* @__PURE__ */ h(Th, null, "产品 / 基体"), /* @__PURE__ */ h(Th, null, "合计"), /* @__PURE__ */ h(Th, null, "组分"), /* @__PURE__ */ h(Th, null, "保密 / 来源"), /* @__PURE__ */ h(Th, null, "状态 / 版本"), /* @__PURE__ */ h(Th, null, "操作"))), /* @__PURE__ */ h("tbody", null, items.map((f) => {
    const acts = actionLabels(rowActions(f, "formula"));
    const totalOk = f.total_pct !== null && f.total_pct !== void 0 && Math.abs(Number(f.total_pct) - 100) <= 0.1001;
    return /* @__PURE__ */ h("tr", { key: f.id }, /* @__PURE__ */ h("td", { style: { minWidth: 170 } }, /* @__PURE__ */ h("div", { className: "xs-table__cell--strong" }, /* @__PURE__ */ h("button", { type: "button", className: "xs-btn xs-btn--link", onClick: () => setDetail({ kind: "formula", id: f.id }) }, f.formula_code || "配方")), /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, f.name || "—")), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("div", null, f.product_grade_code || "—", " ", /* @__PURE__ */ h("span", { className: "xs-muted" }, f.product_name || "")), /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "基体 ", f.base_polymer_code || "—")), /* @__PURE__ */ h("td", { className: "xs-table__num" }, f.masked ? /* @__PURE__ */ h("span", { className: "xs-mask" }, "•••") : f.total_pct !== null && f.total_pct !== void 0 ? /* @__PURE__ */ h(Badge, { tone: totalOk ? "success" : "danger" }, Number(f.total_pct).toFixed(3), "%") : "—"), /* @__PURE__ */ h("td", { className: "xs-table__num" }, f.component_count ?? "—"), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("span", { className: "xs-tag" }, f.confidentiality || "—"), " ", /* @__PURE__ */ h("span", { className: "xs-small xs-muted" }, f.source || "")), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h(StatusBadge, { map: MD_STATUS, status: f.status, fallback: f.status_label }), /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "v", f.version_no ?? "—")), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("div", { className: "xs-inline-actions" }, /* @__PURE__ */ h(Button, { size: "sm", variant: "secondary", icon: "eye", onClick: () => setDetail({ kind: "formula", id: f.id }) }, "查看"), acts.slice(0, 2).map((a) => /* @__PURE__ */ h(Button, { key: a, size: "sm", variant: a === "retire" ? "danger-ghost" : a === "approve" || a === "publish" ? "primary" : "secondary", onClick: () => quickAction(a, f) }, ACTION_META2[a].label)))));
  }))) : null, tab === "process" ? /* @__PURE__ */ h(TableWrap, { label: "工艺说明" }, /* @__PURE__ */ h("thead", null, /* @__PURE__ */ h("tr", null, /* @__PURE__ */ h(Th, null, "工艺窗口"), /* @__PURE__ */ h(Th, null, "产品 / 依据"), /* @__PURE__ */ h(Th, null, "阶段"), /* @__PURE__ */ h(Th, null, "参数数"), /* @__PURE__ */ h(Th, null, "状态 / 版本"), /* @__PURE__ */ h(Th, null, "最近更新"), /* @__PURE__ */ h(Th, null, "操作"))), /* @__PURE__ */ h("tbody", null, items.map((g) => {
    const gid = g.window_group_id || g.id;
    const acts = actionLabels(rowActions(g, "process"));
    return /* @__PURE__ */ h("tr", { key: gid }, /* @__PURE__ */ h("td", { style: { minWidth: 160 } }, /* @__PURE__ */ h("div", { className: "xs-table__cell--strong" }, /* @__PURE__ */ h("button", { type: "button", className: "xs-btn xs-btn--link", onClick: () => setDetail({ kind: "process", id: gid }) }, g.basis_formula_ref || gid)), /* @__PURE__ */ h("div", { className: "xs-small xs-muted xs-mono" }, gid)), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("div", null, g.product_grade_code || "—", " ", /* @__PURE__ */ h("span", { className: "xs-muted" }, g.product_name || "")), /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "依据 ", g.basis_formula_ref || "—")), /* @__PURE__ */ h("td", null, (g.stages || []).length ? (g.stages || []).join(" / ") : g.stage || "—"), /* @__PURE__ */ h("td", { className: "xs-table__num" }, g.param_count ?? (g.params || []).length), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h(StatusBadge, { map: MD_STATUS, status: g.status, fallback: g.status_label }), /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "v", g.version_no ?? 1)), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("div", null, fmtRelative(g.updated_at)), /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, fmtDateTime(g.updated_at))), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("div", { className: "xs-inline-actions" }, /* @__PURE__ */ h(Button, { size: "sm", variant: "secondary", icon: "eye", onClick: () => setDetail({ kind: "process", id: gid }) }, "查看"), acts.slice(0, 2).map((a) => /* @__PURE__ */ h(Button, { key: a, size: "sm", variant: a === "retire" ? "danger-ghost" : a === "approve" || a === "publish" ? "primary" : "secondary", onClick: () => quickAction(a, g) }, ACTION_META2[a].label)))));
  }))) : null, tab === "patents" ? /* @__PURE__ */ h(TableWrap, { label: "专利与标准" }, /* @__PURE__ */ h("thead", null, /* @__PURE__ */ h("tr", null, /* @__PURE__ */ h(Th, null, "标题 / 编号"), /* @__PURE__ */ h(Th, null, "类型"), /* @__PURE__ */ h(Th, null, "版本"), /* @__PURE__ */ h(Th, null, "状态"), /* @__PURE__ */ h(Th, null, "密级"), /* @__PURE__ */ h(Th, null, "有效期"), /* @__PURE__ */ h(Th, null, "上传人"), /* @__PURE__ */ h(Th, null, "更新时间"), /* @__PURE__ */ h(Th, null, "操作"))), /* @__PURE__ */ h("tbody", null, items.map((a) => /* @__PURE__ */ h("tr", { key: a.id, className: "xs-table__row--clickable", onClick: () => setDetail({ kind: "patents", id: a.id }), onKeyDown: (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      setDetail({ kind: "patents", id: a.id });
    }
  }, tabIndex: 0 }, /* @__PURE__ */ h("td", { style: { minWidth: 220 } }, /* @__PURE__ */ h("div", { className: "xs-table__cell--strong" }, a.title || "（无标题）"), /* @__PURE__ */ h("div", { className: "xs-small xs-muted xs-mono" }, a.asset_key || "—")), /* @__PURE__ */ h("td", null, a.asset_type_label || ASSET_TYPES[a.asset_type] || a.asset_type), /* @__PURE__ */ h("td", { className: "xs-mono" }, "v", a.version_no ?? "—"), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h(StatusBadge, { map: KA_STATUS, status: a.status, fallback: a.status_label })), /* @__PURE__ */ h("td", null, a.classification_label || a.classification || "—"), /* @__PURE__ */ h("td", { className: "xs-small" }, a.valid_from || "—", " ~ ", a.valid_to || "长期"), /* @__PURE__ */ h("td", null, a.uploaded_by_name || "—"), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("div", null, fmtRelative(a.updated_at || a.created_at))), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h(Button, { size: "sm", variant: "secondary", icon: "eye", onClick: (e) => {
    e.stopPropagation();
    setDetail({ kind: "patents", id: a.id });
  } }, "查看")))))) : null, /* @__PURE__ */ h(
    Pagination,
    {
      page: Number(query.page) || 1,
      pageSize: Number(query.page_size) || 20,
      total,
      onChange: (p) => setQuery({ page: p }, { resetPage: false }),
      onPageSize: (s) => setQuery({ page_size: s, page: 1 }),
      label: "基础资料分页"
    }
  ))), canReadImports ? /* @__PURE__ */ h("div", { style: { marginTop: 24 } }, /* @__PURE__ */ h(
    Card,
    {
      title: "最近导入任务",
      subtitle: "导入任务与回执记录；点击“恢复查看”查看进度、暂停/取消/重试或下载回执",
      actions: /* @__PURE__ */ h(Button, { size: "sm", icon: "refresh", onClick: recentRes.reload }, "刷新任务")
    },
    recentRes.loading && !recentRes.data ? /* @__PURE__ */ h(LoadingBlock, { label: "正在加载导入任务", rows: 2 }) : recentRes.error && !recentRes.data ? /* @__PURE__ */ h(ErrorState, { error: recentRes.error, title: "导入任务加载失败", compact: true, onRetry: recentRes.reload }) : !recentJobs.length ? /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "暂无导入任务。点击页头“导入数据”开始：先预检、再确认提交；超过同步阈值会自动转后台任务。") : /* @__PURE__ */ h(TableWrap, { label: "最近导入任务", tableClassName: "xs-table--compact" }, /* @__PURE__ */ h("thead", null, /* @__PURE__ */ h("tr", null, /* @__PURE__ */ h(Th, null, "类型 / 文件"), /* @__PURE__ */ h(Th, null, "状态"), /* @__PURE__ */ h(Th, null, "进度"), /* @__PURE__ */ h(Th, null, "处理行"), /* @__PURE__ */ h(Th, null, "创建时间"), /* @__PURE__ */ h(Th, null, "操作"))), /* @__PURE__ */ h("tbody", null, recentJobs.map((j) => {
      const s = j.stats || {};
      return /* @__PURE__ */ h("tr", { key: j.id }, /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("div", { className: "xs-strong" }, j.kind_label || labelOf(Object.fromEntries(IMPORT_KINDS.map((k) => [k.value, k.label])), j.kind, j.kind)), /* @__PURE__ */ h("div", { className: "xs-small xs-muted xs-mono" }, j.id), /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, j.original_name || "—")), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h(StatusBadge, { map: IMPORT_STATUS, status: j.status, fallback: j.status_label })), /* @__PURE__ */ h("td", { style: { minWidth: 90 } }, /* @__PURE__ */ h("div", { className: "xs-small xs-mono" }, j.progress ?? 0, "%")), /* @__PURE__ */ h("td", { className: "xs-small" }, s.processed ?? j.processed_rows ?? 0, " / ", s.total ?? j.row_count ?? 0, s.pending_confirmation ? /* @__PURE__ */ h("div", { style: { color: "var(--xs-color-warning)" } }, "待确认 ", s.pending_confirmation) : null, s.errors || s.compliance_failed ? /* @__PURE__ */ h("div", { style: { color: "var(--xs-color-danger)" } }, "错误 ", (s.errors || 0) + (s.compliance_failed || 0)) : null), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("div", null, fmtRelative(j.created_at)), /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, fmtDateTime(j.created_at))), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h(
        Button,
        {
          size: "sm",
          icon: "arrowRight",
          onClick: () => {
            const saved = ctx.route.query.job;
            const next = { kind: j.kind, resumeJobId: j.id };
            setWizard(next);
            setWizardKey((n) => n + 1);
            if (saved !== j.id) setQuery({ job: j.id }, { resetPage: false });
          }
        },
        "恢复查看"
      )));
    })))
  )) : null, /* @__PURE__ */ h(
    MdDetailDrawer,
    {
      kind: detail ? detail.kind : tab,
      id: detail ? detail.id : "",
      open: !!detail && detail.kind !== "patents",
      ctx,
      refreshKey: detailRefresh,
      onClose: () => setDetail(null),
      onAction: (act, target) => setAction({ action: act, target, dlgKind: detail ? detail.kind : tab, dlgId: detail ? detail.id : "" })
    }
  ), /* @__PURE__ */ h(PatentDrawer, { id: detail && detail.kind === "patents" ? detail.id : "", open: !!detail && detail.kind === "patents", ctx, onClose: () => setDetail(null) }), /* @__PURE__ */ h(
    MdActionModal,
    {
      action: action ? action.action : "",
      target: action ? action.target : null,
      ctx,
      onClose: () => setAction(null),
      onDone: () => {
        const act = action;
        setAction(null);
        reloadAll();
        const detailId = act && (act.dlgId || act.ref && act.ref.id);
        if (detailId) {
          setDetailRefresh((n) => n + 1);
          setDetail((d) => d ? { ...d } : d);
        }
      }
    }
  ), /* @__PURE__ */ h(
    ProductDraftModal,
    {
      open: productModal,
      ctx,
      onClose: () => setProductModal(false),
      onDone: (res) => {
        setProductModal(false);
        reloadAll();
        if (res && res.id) setDetail({ kind: "products", id: res.id });
      }
    }
  ), /* @__PURE__ */ h(
    ImportWizard,
    {
      key: `wiz-${wizardKey}`,
      open: !!wizard,
      ctx,
      initialKind: wizard ? wizard.kind : tabConf.importKind,
      resumeJobId: wizard ? wizard.resumeJobId : "",
      recentJobs,
      onClose: closeWizard,
      onJob,
      onComplete: onJobComplete
    }
  ));
}

// plugins/xiaosu-workbench/client/src/pages/SettingsPage.jsx
var import_react14 = require("react");
var TABS2 = [
  { id: "org", label: "基础与组织", icon: "settings" },
  { id: "users", label: "用户与权限", icon: "users" },
  { id: "knowledge", label: "知识库与 MCP", icon: "book" },
  { id: "models", label: "模型与工具", icon: "bot" },
  { id: "schedules", label: "定时任务与同步", icon: "clock" },
  { id: "governance", label: "通知/审批与审计", icon: "shield" }
];
var TAB_IDS = TABS2.map((t) => t.id);
var TZ_OPTIONS = ["Asia/Shanghai", "UTC", "Asia/Tokyo", "Asia/Singapore", "Europe/London", "America/New_York", "America/Los_Angeles"];
var TOOL_OPTIONS = [
  ["catalog.match", "产品目录匹配（catalog.match）"],
  ["formula.check", "配方校验（formula.check）"],
  ["property.compare_normalized", "归一化物性比较（property.compare_normalized）"],
  ["evidence.verify", "证据核验（evidence.verify）"],
  ["cost.estimate", "成本估算（cost.estimate）"],
  ["risk.review", "风险审查（risk.review）"]
];
var TASK_FILTER_STATUS = ["succeeded", "failed", "running", "queued", "warning", "timeout", "cancelled", "skipped"];
var AUDIT_RESULT_OPTIONS = ["", "success", "failed", "denied", "conflict"];
var CRON_EXAMPLES = [
  ["0 9 * * *", "每天 09:00"],
  ["*/30 * * * *", "每 30 分钟"],
  ["0 8 * * 1", "每周一 08:00"],
  ["0 * * * *", "每小时整点"],
  ["30 9 * * 1-5", "工作日 09:30"]
];
var ROLE_OPTIONS = ["admin", "sales", "engineer", "process", "quality", "knowledge_admin", "viewer"];
function normalizeTab2(t) {
  const s = String(t || "").toLowerCase();
  if (["org", "organization", "basic", "基础与组织"].includes(s)) return "org";
  if (["users", "user", "用户与权限"].includes(s)) return "users";
  if (["knowledge", "weknora", "mcp", "知识库与 mcp", "知识库与mcp"].includes(s)) return "knowledge";
  if (["models", "model", "tools", "模型与工具"].includes(s)) return "models";
  if (["schedules", "schedule", "tasks", "定时任务与同步"].includes(s)) return "schedules";
  if (["governance", "notifications", "approvals", "audit", "通知/审批与审计"].includes(s)) return "governance";
  return "org";
}
function SaveRow({ busy, error, onSave, onReload, note, label = "保存配置" }) {
  return /* @__PURE__ */ h("div", { className: "xs-stack xs-stack--sm" }, error && error._local ? /* @__PURE__ */ h(Notice, { tone: "warning" }, error.message) : null, error && !error._local ? /* @__PURE__ */ h(
    Notice,
    {
      tone: error.status === 409 ? "warning" : "danger",
      title: error.status === 409 ? "配置版本冲突，未写入任何变更" : "保存失败",
      action: error.status === 409 ? /* @__PURE__ */ h(Button, { size: "sm", icon: "refresh", onClick: onReload }, "重新加载最新配置") : null
    },
    errorText(error),
    errorMeta(error) ? /* @__PURE__ */ h("div", { className: "xs-small xs-mono", style: { marginTop: 4 } }, errorMeta(error)) : null
  ) : null, /* @__PURE__ */ h("div", { className: "xs-row" }, /* @__PURE__ */ h(Button, { variant: "primary", icon: "check", loading: !!busy, disabled: !!busy, onClick: onSave }, busy ? "保存中…" : label), /* @__PURE__ */ h("span", { className: "xs-small xs-muted" }, note || "保存会生成新的配置版本并写入审计；仅提交本页分组。密钥类字段只提交新值，不回显已保存明文。")));
}
function cronHint(cron) {
  if (!cron || !String(cron).trim()) return "请输入 5 段 cron 表达式（分 时 日 月 周），如 0 9 * * *。";
  const ex = CRON_EXAMPLES.find(([c]) => c === String(cron).trim());
  return ex ? `示例匹配：${ex[1]}；保存后由服务端校验 cron/时区并计算下次运行时间。` : "5 段 cron：分 时 日 月 周；支持 * 、*/n、列表与范围；保存后由服务端校验并预览下次运行。";
}
function UserModal({ modal, ctx, roles, onClose, onDone }) {
  const open = !!modal;
  const editing = modal && modal.mode === "edit";
  const u = modal && modal.user;
  const [form, setForm] = (0, import_react14.useState)({ name: "", email: "", role: "sales", title: "", active: true });
  const [error, setError] = (0, import_react14.useState)(null);
  const [busy, setBusy] = (0, import_react14.useState)(false);
  (0, import_react14.useEffect)(() => {
    if (!open) return;
    setError(null);
    setBusy(false);
    if (editing && u) setForm({ name: u.name || "", email: u.email || "", role: u.role || "sales", title: u.title || "", active: u.active !== false });
    else setForm({ name: "", email: "", role: "sales", title: "", active: true });
  }, [open, editing, u && u.id]);
  const submit = async () => {
    if (busy) return;
    const errs = [];
    if (!form.name.trim()) errs.push("姓名必填");
    if (!editing && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(form.email.trim())) errs.push("邮箱格式不正确");
    if (!ROLE_OPTIONS.includes(form.role)) errs.push("请选择有效角色");
    if (errs.length) {
      setError({ _local: true, message: errs.join("；") });
      return;
    }
    setBusy(true);
    setError(null);
    try {
      let res;
      if (editing) {
        res = await api.updateUser(u.id, { name: form.name.trim(), title: form.title.trim() || "", role: form.role, active: !!form.active });
      } else {
        res = await api.createUser({ name: form.name.trim(), email: form.email.trim(), role: form.role, title: form.title.trim() || "" });
      }
      ctx.toast("success", editing ? `用户「${res.name || form.name}」已更新` : `用户「${res.name || form.name}」已创建`);
      onDone(res || {});
    } catch (e) {
      setError(e);
      if (e && e.status === 409 && e.code === "EMAIL_EXISTS") ctx.toast("warning", "该邮箱已存在，请更换邮箱");
    } finally {
      setBusy(false);
    }
  };
  return /* @__PURE__ */ h(
    Modal,
    {
      open,
      title: editing ? `编辑用户 · ${u ? u.name : ""}` : "新增用户",
      subtitle: editing ? "角色/启用状态变更将即时生效并写审计；不能停用或降级最后一个管理员。" : "新增用户为非演示账号；演示认证下请通过种子演示用户切换验收角色，生产接入 OIDC 后使用。",
      size: "wide",
      icon: "user",
      onClose: () => !busy && onClose(),
      dirty: !busy && !!(form.name && form.name !== (editing && u ? u.name || "" : "")),
      footer: /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(Button, { onClick: onClose, disabled: busy }, "取消"), /* @__PURE__ */ h(Button, { variant: "primary", icon: "check", loading: busy, disabled: busy, onClick: submit }, editing ? "保存修改" : "创建用户"))
    },
    /* @__PURE__ */ h("div", { className: "xs-stack xs-stack--sm" }, /* @__PURE__ */ h("div", { className: "xs-form-grid" }, /* @__PURE__ */ h(Field, { label: "姓名", htmlFor: "xs-us-name", required: true }, /* @__PURE__ */ h(Input, { id: "xs-us-name", value: form.name, onChange: (e) => setForm((f) => ({ ...f, name: e.target.value })), placeholder: "用户姓名", autoFocus: true, "data-autofocus": "true" })), /* @__PURE__ */ h(Field, { label: "邮箱", htmlFor: "xs-us-email", required: !editing, hint: editing ? "邮箱作为登录映射键，创建后不可修改" : "同租户内唯一；用于身份映射" }, /* @__PURE__ */ h(Input, { id: "xs-us-email", type: "email", value: form.email, disabled: editing, onChange: (e) => setForm((f) => ({ ...f, email: e.target.value })), placeholder: "name@company.com" })), /* @__PURE__ */ h(Field, { label: "角色", htmlFor: "xs-us-role", required: true, hint: "角色决定可见模块与可执行操作；后端强制校验" }, /* @__PURE__ */ h(Select, { id: "xs-us-role", value: form.role, onChange: (e) => setForm((f) => ({ ...f, role: e.target.value })) }, ROLE_OPTIONS.map((r) => /* @__PURE__ */ h("option", { key: r, value: r }, ROLE_LABELS[r] || r, "（", r, "）")))), /* @__PURE__ */ h(Field, { label: "职位 / 标题", htmlFor: "xs-us-title" }, /* @__PURE__ */ h(Input, { id: "xs-us-title", value: form.title, onChange: (e) => setForm((f) => ({ ...f, title: e.target.value })), placeholder: "例如：材料工程师 / 采购经理" }))), editing ? /* @__PURE__ */ h(
      Switch,
      {
        id: "xs-us-active",
        checked: !!form.active,
        onChange: (v) => setForm((f) => ({ ...f, active: v })),
        label: "启用账号（停用后该用户无法访问，已产生的审计/记录保留）"
      }
    ) : null, editing && u && u.is_demo ? /* @__PURE__ */ h(Notice, { tone: "info" }, "该用户为演示种子用户：仅演示模式下可通过右上角头像切换；停用/改角色会影响演示验收。") : null, error && error._local ? /* @__PURE__ */ h(Notice, { tone: "warning" }, error.message) : null, error && !error._local ? /* @__PURE__ */ h(Notice, { tone: "danger", title: "保存失败" }, errorText(error), errorMeta(error) ? /* @__PURE__ */ h("div", { className: "xs-small xs-mono" }, errorMeta(error)) : null) : null)
  );
}
function UsersTab({ ctx, reloadTick }) {
  const res = useResource(() => api.users(), [ctx.pageNonce, reloadTick]);
  const [modal, setModal] = (0, import_react14.useState)(null);
  const users = listOf(res.data);
  const roles = res.data && res.data.roles || [];
  const activeAdmins = users.filter((u) => u.active && u.role === "admin").length;
  return /* @__PURE__ */ h("div", { className: "xs-stack" }, /* @__PURE__ */ h(
    Card,
    {
      title: "用户与角色",
      subtitle: "角色标签与权限由后端 RBAC 定义；不能移除最后一个管理员，不能自行提权。",
      actions: /* @__PURE__ */ h(Button, { variant: "primary", icon: "plus", onClick: () => setModal({ mode: "create" }) }, "新增用户")
    },
    res.loading && !res.data ? /* @__PURE__ */ h(LoadingBlock, { label: "正在加载用户", rows: 4 }) : res.error && !res.data ? /* @__PURE__ */ h(ErrorState, { error: res.error, title: "用户列表加载失败", onRetry: res.reload }) : !users.length ? /* @__PURE__ */ h(EmptyState2, { icon: "users", title: "暂无用户", description: "至少需要保留一位启用状态的管理员；可点击“新增用户”邀请成员。", compact: true }) : /* @__PURE__ */ h(TableWrap, { label: "用户列表" }, /* @__PURE__ */ h("thead", null, /* @__PURE__ */ h("tr", null, /* @__PURE__ */ h(Th, null, "姓名 / 邮箱"), /* @__PURE__ */ h(Th, null, "角色"), /* @__PURE__ */ h(Th, null, "职位"), /* @__PURE__ */ h(Th, null, "状态"), /* @__PURE__ */ h(Th, null, "创建时间"), /* @__PURE__ */ h(Th, null, "操作"))), /* @__PURE__ */ h("tbody", null, users.map((u) => /* @__PURE__ */ h("tr", { key: u.id }, /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("div", { className: "xs-table__cell--strong" }, u.name, " ", u.id === (ctx.me && ctx.me.id) ? /* @__PURE__ */ h(Badge, { tone: "accent" }, "当前用户") : null, " ", u.is_demo ? /* @__PURE__ */ h(Badge, { tone: "neutral" }, "演示") : null), /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, u.email)), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h(Badge, { tone: u.role === "admin" ? "warning" : "neutral" }, u.role_label || ROLE_LABELS[u.role] || u.role), /* @__PURE__ */ h("div", { className: "xs-small xs-muted xs-mono" }, u.role)), /* @__PURE__ */ h("td", null, u.title || "—"), /* @__PURE__ */ h("td", null, u.active ? /* @__PURE__ */ h(Badge, { tone: "success" }, "启用") : /* @__PURE__ */ h(Badge, { tone: "danger" }, "停用")), /* @__PURE__ */ h("td", { className: "xs-small" }, fmtDateTime(u.created_at)), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h(Button, { size: "sm", variant: "secondary", icon: "edit", onClick: () => setModal({ mode: "edit", user: u }) }, "编辑")))))),
    res.error && res.data ? /* @__PURE__ */ h("div", { style: { marginTop: 10 } }, /* @__PURE__ */ h(ErrorState, { error: res.error, title: "刷新用户失败（显示上次加载结果）", compact: true, onRetry: res.reload })) : null,
    /* @__PURE__ */ h("div", { style: { marginTop: 10 } }, /* @__PURE__ */ h(Notice, { tone: "info" }, "当前启用管理员 ", activeAdmins, " 位；保存用户变更前请确认至少保留一位启用管理员，否则服务端会拒绝。"))
  ), /* @__PURE__ */ h(Card, { title: "角色权限说明", subtitle: "权限键由服务端强制校验；前端隐藏/禁用仅用于避免误操作，不作为安全边界。" }, roles.length ? /* @__PURE__ */ h("div", { className: "xs-col xs-col--tight" }, roles.map((r) => /* @__PURE__ */ h("details", { className: "xs-candidate__details", key: r.id }, /* @__PURE__ */ h("summary", null, r.label || ROLE_LABELS[r.id] || r.id, " ", /* @__PURE__ */ h("span", { className: "xs-tag xs-mono" }, r.id), /* @__PURE__ */ h("span", { className: "xs-small xs-muted", style: { fontWeight: 400 } }, " · ", r.permissions.length, " 项权限")), /* @__PURE__ */ h("div", { className: "xs-small xs-muted", style: { marginTop: 6, display: "flex", gap: 4, flexWrap: "wrap" } }, (r.permissions || []).map((p) => /* @__PURE__ */ h("span", { className: "xs-code", key: p }, p)))))) : /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "角色权限说明随用户接口一并返回；当前未加载。")), /* @__PURE__ */ h(
    UserModal,
    {
      modal,
      ctx,
      roles,
      onClose: () => setModal(null),
      onDone: () => {
        setModal(null);
        res.reload();
        if (ctx.reloadMe) ctx.reloadMe();
      }
    }
  ));
}
function ScheduleModal({ modal, ctx, onClose, onDone }) {
  const open = !!modal;
  const editing = modal && modal.mode === "edit";
  const job = modal && modal.job;
  const [form, setForm] = (0, import_react14.useState)({ code: "", name: "", description: "", cron: "0 9 * * *", timezone: "Asia/Shanghai", enabled: true, retry_limit: 2, timeout_seconds: 300 });
  const [error, setError] = (0, import_react14.useState)(null);
  const [busy, setBusy] = (0, import_react14.useState)(false);
  (0, import_react14.useEffect)(() => {
    if (!open) return;
    setError(null);
    setBusy(false);
    if (editing && job) {
      setForm({ code: job.code || "", name: job.name || "", description: job.description || "", cron: job.cron || "", timezone: job.timezone || "Asia/Shanghai", enabled: job.enabled !== false, retry_limit: job.retry_limit ?? 2, timeout_seconds: job.timeout_seconds ?? 300 });
    } else {
      setForm({ code: "", name: "", description: "", cron: "0 9 * * *", timezone: "Asia/Shanghai", enabled: true, retry_limit: 2, timeout_seconds: 300 });
    }
  }, [open, editing, job && job.id]);
  const submit = async () => {
    if (busy) return;
    const errs = [];
    if (!editing && !/^[a-z][a-z0-9_-]{1,79}$/.test(form.code.trim())) errs.push("任务编码需以小写字母开头，仅含小写字母/数字/_/-（2–80 位）");
    if (!form.name.trim()) errs.push("任务名称必填");
    if (!form.cron.trim()) errs.push("cron 表达式必填（5 段：分 时 日 月 周）");
    const retry = Number(form.retry_limit);
    const timeout = Number(form.timeout_seconds);
    if (isNaN(retry) || retry < 0 || retry > 10) errs.push("重试次数需为 0–10 的整数");
    if (isNaN(timeout) || timeout < 1 || timeout > 86400) errs.push("超时时间需为 1–86400 秒");
    if (errs.length) {
      setError({ _local: true, message: errs.join("；") });
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const payload = { name: form.name.trim(), description: form.description.trim(), cron: form.cron.trim(), timezone: form.timezone, enabled: !!form.enabled, retry_limit: Math.round(retry), timeout_seconds: Math.round(timeout) };
      const res = editing ? await api.updateSchedule(job.id, payload) : await api.createSchedule({ ...payload, code: form.code.trim() });
      ctx.toast("success", editing ? `定时任务「${res.name || payload.name}」已更新` : `定时任务「${res.name || payload.name}」已创建`);
      onDone(res || {});
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };
  return /* @__PURE__ */ h(
    Modal,
    {
      open,
      title: editing ? `编辑定时任务 · ${job ? job.name : ""}` : "新建定时任务",
      subtitle: "cron 与时区由服务端校验并计算下次运行；手工运行会创建独立 task_run，不影响调度计划。",
      size: "wide",
      icon: "clock",
      onClose: () => !busy && onClose(),
      dirty: !busy && !!(form.name && editing && job && form.name !== (job.name || "")),
      footer: /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(Button, { onClick: onClose, disabled: busy }, "取消"), /* @__PURE__ */ h(Button, { variant: "primary", icon: "check", loading: busy, disabled: busy, onClick: submit }, editing ? "保存修改" : "创建任务"))
    },
    /* @__PURE__ */ h("div", { className: "xs-stack xs-stack--sm" }, /* @__PURE__ */ h("div", { className: "xs-form-grid" }, !editing ? /* @__PURE__ */ h(Field, { label: "任务编码", htmlFor: "xs-sc-code", required: true, hint: "小写字母开头，2–80 位；创建后不可修改" }, /* @__PURE__ */ h(Input, { id: "xs-sc-code", value: form.code, onChange: (e) => setForm((f) => ({ ...f, code: e.target.value })), placeholder: "例如 nightly-data-check", autoFocus: true, "data-autofocus": "true" })) : null, /* @__PURE__ */ h(Field, { label: "任务名称", htmlFor: "xs-sc-name", required: true }, /* @__PURE__ */ h(Input, { id: "xs-sc-name", value: form.name, onChange: (e) => setForm((f) => ({ ...f, name: e.target.value })), placeholder: "例如 物性有效期扫描" })), /* @__PURE__ */ h(Field, { label: "cron 表达式", htmlFor: "xs-sc-cron", required: true, hint: cronHint(form.cron) }, /* @__PURE__ */ h(Input, { id: "xs-sc-cron", className: "xs-mono", value: form.cron, onChange: (e) => setForm((f) => ({ ...f, cron: e.target.value })), placeholder: "0 9 * * *" })), /* @__PURE__ */ h(Field, { label: "时区", htmlFor: "xs-sc-tz", required: true }, /* @__PURE__ */ h(Select, { id: "xs-sc-tz", value: form.timezone, onChange: (e) => setForm((f) => ({ ...f, timezone: e.target.value })) }, Array.from(new Set([...TZ_OPTIONS, form.timezone].filter(Boolean))).map((tz) => /* @__PURE__ */ h("option", { key: tz, value: tz }, tz)))), /* @__PURE__ */ h(Field, { label: "失败重试次数", htmlFor: "xs-sc-retry", hint: "0–10 次；失败写任务日志并可重试" }, /* @__PURE__ */ h(Input, { id: "xs-sc-retry", type: "number", min: "0", max: "10", value: form.retry_limit, onChange: (e) => setForm((f) => ({ ...f, retry_limit: e.target.value })) })), /* @__PURE__ */ h(Field, { label: "超时（秒）", htmlFor: "xs-sc-timeout", hint: "1–86400；超时记为失败/死信" }, /* @__PURE__ */ h(Input, { id: "xs-sc-timeout", type: "number", min: "1", max: "86400", value: form.timeout_seconds, onChange: (e) => setForm((f) => ({ ...f, timeout_seconds: e.target.value })) })), /* @__PURE__ */ h(Field, { label: "任务描述", htmlFor: "xs-sc-desc", className: "xs-field--full" }, /* @__PURE__ */ h(Input, { id: "xs-sc-desc", value: form.description, onChange: (e) => setForm((f) => ({ ...f, description: e.target.value })), placeholder: "用途与注意事项（可选）" }))), /* @__PURE__ */ h("div", null, /* @__PURE__ */ h(Switch, { id: "xs-sc-enabled", checked: !!form.enabled, onChange: (v) => setForm((f) => ({ ...f, enabled: v })), label: "启用调度（停用后不自动触发，仍可手工运行）" })), /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "常用 cron：", CRON_EXAMPLES.map(([c, l]) => `${c}（${l}）`).join("；"), "。"), error && error._local ? /* @__PURE__ */ h(Notice, { tone: "warning" }, error.message) : null, error && !error._local ? /* @__PURE__ */ h(Notice, { tone: "danger", title: "保存失败" }, errorText(error), errorMeta(error) ? /* @__PURE__ */ h("div", { className: "xs-small xs-mono" }, errorMeta(error)) : null) : null)
  );
}
function SchedulesTab({ ctx, onChanged }) {
  const [tick, setTick] = (0, import_react14.useState)(0);
  const res = useResource(() => api.schedules(), [ctx.pageNonce, tick]);
  const [taskFilter, setTaskFilter] = (0, import_react14.useState)({ status: "", page: 1 });
  const tasksRes = useResource(() => api.tasks({ status: taskFilter.status || void 0, page: taskFilter.page, page_size: 10 }), [ctx.pageNonce, tick, taskFilter.status, taskFilter.page]);
  const [modal, setModal] = (0, import_react14.useState)(null);
  const [busyId, setBusyId] = (0, import_react14.useState)("");
  const [runResult, setRunResult] = (0, import_react14.useState)(null);
  const [actionError, setActionError] = (0, import_react14.useState)(null);
  const jobs = listOf(res.data);
  const tasks = listOf(tasksRes.data);
  const taskTotal = totalOf(tasksRes.data, tasks);
  const refresh = () => {
    setTick((n) => n + 1);
    if (onChanged) onChanged();
  };
  const runJob = async (job) => {
    if (busyId) return;
    setBusyId(job.id);
    setActionError(null);
    try {
      const t = await api.runSchedule(job.id);
      setRunResult(t || {});
      const st = (TASK_STATUS[t && t.status] || {}).label || t && t.status || "完成";
      ctx.toast(t && t.status === "succeeded" ? "success" : t && t.status === "failed" ? "error" : "info", `手工运行「${job.name}」：${st}${t && t.duration_ms !== void 0 && t.duration_ms !== null ? `（${fmtElapsed(t.duration_ms)}）` : ""}`, t && t.summary ? { detail: t.summary } : void 0);
      refresh();
    } catch (e) {
      setActionError(e);
      ctx.toast("error", `运行失败：${errorText(e)}`, { error: e });
    } finally {
      setBusyId("");
    }
  };
  const toggleJob = async (job, enabled) => {
    if (busyId) return;
    setBusyId(job.id);
    setActionError(null);
    try {
      const r = await api.updateSchedule(job.id, { enabled });
      ctx.toast("success", `已${enabled ? "启用" : "停用"}定时任务「${r.name || job.name}」`);
      refresh();
    } catch (e) {
      setActionError(e);
      ctx.toast("error", `切换失败：${errorText(e)}`, { error: e });
    } finally {
      setBusyId("");
    }
  };
  const retry = async (task) => {
    if (busyId) return;
    setBusyId(task.id);
    setActionError(null);
    try {
      const r = await api.retryTask(task.id);
      ctx.toast("success", `已重试任务：${r && r.status_label || r && r.status || "已创建重试记录"}`);
      refresh();
    } catch (e) {
      setActionError(e);
      ctx.toast("error", `重试失败：${errorText(e)}`, { error: e });
    } finally {
      setBusyId("");
    }
  };
  return /* @__PURE__ */ h("div", { className: "xs-stack" }, /* @__PURE__ */ h(
    Card,
    {
      title: "定时任务",
      subtitle: "物性到期扫描、WeKnora 增量同步、专利法律状态刷新等；可启停、编辑 cron/时区、手工运行；变更由服务端校验并写审计。",
      actions: /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(Button, { icon: "refresh", onClick: refresh }, "刷新"), /* @__PURE__ */ h(Button, { variant: "primary", icon: "plus", onClick: () => setModal({ mode: "create" }) }, "新建任务"))
    },
    res.loading && !res.data ? /* @__PURE__ */ h(LoadingBlock, { label: "正在加载定时任务", rows: 4 }) : res.error && !res.data ? /* @__PURE__ */ h(ErrorState, { error: res.error, title: "定时任务加载失败", onRetry: res.reload }) : !jobs.length ? /* @__PURE__ */ h(EmptyState2, { icon: "clock", title: "还没有定时任务", description: "新建定时任务以扫描物性有效期、同步知识库或刷新专利状态；也可以等待种子初始化。", action: /* @__PURE__ */ h(Button, { variant: "primary", icon: "plus", onClick: () => setModal({ mode: "create" }) }, "新建任务"), compact: true }) : /* @__PURE__ */ h(TableWrap, { label: "定时任务列表" }, /* @__PURE__ */ h("thead", null, /* @__PURE__ */ h("tr", null, /* @__PURE__ */ h(Th, null, "任务"), /* @__PURE__ */ h(Th, null, "cron / 时区"), /* @__PURE__ */ h(Th, null, "下次运行"), /* @__PURE__ */ h(Th, null, "上次运行 / 状态"), /* @__PURE__ */ h(Th, null, "启用"), /* @__PURE__ */ h(Th, null, "操作"))), /* @__PURE__ */ h("tbody", null, jobs.map((j) => {
      const st = TASK_STATUS[j.last_status] || null;
      const busy = busyId === j.id;
      return /* @__PURE__ */ h("tr", { key: j.id }, /* @__PURE__ */ h("td", { style: { minWidth: 190 } }, /* @__PURE__ */ h("div", { className: "xs-table__cell--strong" }, j.name || j.code), /* @__PURE__ */ h("div", { className: "xs-small xs-muted xs-mono" }, j.code), j.description ? /* @__PURE__ */ h("div", { className: "xs-small xs-muted xs-clamp-1", style: { maxWidth: 240 }, title: j.description }, j.description) : null), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("span", { className: "xs-code" }, j.cron), /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, j.timezone || "—")), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("div", null, j.next_run_at ? fmtDateTime(j.next_run_at) : j.enabled ? "—" : "已停用"), /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, j.next_run_at ? fmtRelative(j.next_run_at) : "")), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("div", null, j.last_run_at ? fmtDateTime(j.last_run_at) : "从未运行"), /* @__PURE__ */ h("div", { className: "xs-row xs-row--tight" }, j.last_status ? /* @__PURE__ */ h(StatusBadge, { map: TASK_STATUS, status: j.last_status, fallback: j.last_status }) : /* @__PURE__ */ h(Badge, { tone: "neutral" }, "尚无状态"), j.last_summary ? /* @__PURE__ */ h("span", { className: "xs-small xs-muted xs-clamp-1", style: { maxWidth: 180 }, title: j.last_summary }, j.last_summary) : null)), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h(
        Switch,
        {
          id: `xs-job-enabled-${j.id}`,
          checked: !!j.enabled,
          disabled: busy,
          onChange: (v) => toggleJob(j, v),
          label: j.enabled ? "已启用" : "已停用"
        }
      )), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("div", { className: "xs-inline-actions" }, /* @__PURE__ */ h(Button, { size: "sm", variant: "primary", icon: "play", loading: busy, disabled: !!busyId, onClick: () => runJob(j) }, "立即运行"), /* @__PURE__ */ h(Button, { size: "sm", variant: "secondary", icon: "edit", onClick: () => setModal({ mode: "edit", job: j }) }, "编辑"))));
    }))),
    actionError ? /* @__PURE__ */ h("div", { style: { marginTop: 10 } }, /* @__PURE__ */ h(ErrorState, { error: actionError, title: "操作失败", compact: true, onRetry: () => setActionError(null) })) : null,
    runResult ? /* @__PURE__ */ h("div", { style: { marginTop: 12 }, "aria-live": "polite" }, /* @__PURE__ */ h(
      Notice,
      {
        tone: runResult.status === "succeeded" ? "success" : runResult.status === "failed" ? "danger" : runResult.status === "partial" ? "warning" : "info",
        title: /* @__PURE__ */ h("span", { className: "xs-row xs-row--tight" }, /* @__PURE__ */ h("span", null, "手工运行结果：", runResult.job_name || runResult.job_code || "任务"), /* @__PURE__ */ h(StatusBadge, { map: TASK_STATUS, status: runResult.status, fallback: runResult.status_label })),
        onClose: () => setRunResult(null),
        action: /* @__PURE__ */ h("div", { className: "xs-row" }, /* @__PURE__ */ h("span", { className: "xs-small xs-muted" }, "本次运行已写入任务日志（独立 task_run，不影响调度计划）。"))
      },
      /* @__PURE__ */ h("div", { className: "xs-small" }, "任务 ID ", /* @__PURE__ */ h("span", { className: "xs-mono" }, runResult.id), runResult.attempt !== void 0 ? ` · 第 ${runResult.attempt} 次尝试` : "", runResult.duration_ms !== void 0 && runResult.duration_ms !== null ? ` · 耗时 ${fmtElapsed(runResult.duration_ms)}` : "", runResult.trigger ? ` · 触发方式 ${runResult.trigger}` : ""),
      runResult.summary ? /* @__PURE__ */ h("div", { className: "xs-small", style: { marginTop: 4 } }, "摘要：", runResult.summary) : null,
      runResult.trace_id ? /* @__PURE__ */ h("div", { className: "xs-small xs-mono", style: { marginTop: 2 } }, "trace ", runResult.trace_id) : null
    )) : null
  ), /* @__PURE__ */ h(
    Card,
    {
      title: "任务日志",
      subtitle: "append-only 运行账本；失败/部分成功/取消的任务可由管理员重试（生成新的尝试记录，保留源任务）。",
      actions: /* @__PURE__ */ h("div", { className: "xs-row" }, /* @__PURE__ */ h("label", { className: "xs-small xs-muted", htmlFor: "xs-task-status" }, "状态"), /* @__PURE__ */ h(Select, { id: "xs-task-status", value: taskFilter.status, onChange: (e) => setTaskFilter({ status: e.target.value, page: 1 }), style: { width: 130 } }, /* @__PURE__ */ h("option", { value: "" }, "全部状态"), TASK_FILTER_STATUS.map((s) => /* @__PURE__ */ h("option", { key: s, value: s }, TASK_STATUS[s] && TASK_STATUS[s].label || s))), /* @__PURE__ */ h(Button, { size: "sm", icon: "refresh", onClick: () => tasksRes.reload() }, "刷新日志"))
    },
    tasksRes.loading && !tasksRes.data ? /* @__PURE__ */ h(LoadingBlock, { label: "正在加载任务日志", rows: 4 }) : tasksRes.error && !tasksRes.data ? /* @__PURE__ */ h(ErrorState, { error: tasksRes.error, title: "任务日志加载失败", onRetry: tasksRes.reload }) : !tasks.length ? /* @__PURE__ */ h(EmptyState2, { icon: "clock", title: "暂无任务日志", description: "手工运行定时任务或后台作业执行后，会在此显示状态、耗时、摘要与重试记录。", compact: true }) : /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(TableWrap, { label: "任务日志列表" }, /* @__PURE__ */ h("thead", null, /* @__PURE__ */ h("tr", null, /* @__PURE__ */ h(Th, null, "任务"), /* @__PURE__ */ h(Th, null, "状态"), /* @__PURE__ */ h(Th, null, "触发 / 尝试"), /* @__PURE__ */ h(Th, null, "开始时间 / 耗时"), /* @__PURE__ */ h(Th, null, "摘要"), /* @__PURE__ */ h(Th, null, "操作"))), /* @__PURE__ */ h("tbody", null, tasks.map((t) => {
      const canRetry = ["failed", "error", "timeout", "warning"].includes(String(t.status || "").toLowerCase()) || !!t.dead_letter;
      return /* @__PURE__ */ h("tr", { key: t.id }, /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("div", { className: "xs-table__cell--strong" }, t.job_name || t.job_code || "任务"), /* @__PURE__ */ h("div", { className: "xs-small xs-muted xs-mono" }, t.id)), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h(StatusBadge, { map: TASK_STATUS, status: t.status, fallback: t.status_label }), t.dead_letter ? /* @__PURE__ */ h(Badge, { tone: "danger" }, "死信") : null), /* @__PURE__ */ h("td", null, t.trigger || "—", " · 第 ", t.attempt ?? 1, " 次"), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("div", null, fmtDateTime(t.started_at || t.created_at)), /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, t.duration_ms !== void 0 && t.duration_ms !== null ? fmtElapsed(t.duration_ms) : "—", t.finished_at ? ` · 结束 ${fmtDateTime(t.finished_at)}` : "")), /* @__PURE__ */ h("td", { style: { minWidth: 180 } }, /* @__PURE__ */ h("div", { className: "xs-small xs-clamp-2", title: t.summary || "" }, t.summary || "—"), t.trace_id ? /* @__PURE__ */ h("div", { className: "xs-small xs-muted xs-mono" }, "trace ", t.trace_id) : null), /* @__PURE__ */ h("td", null, canRetry ? /* @__PURE__ */ h(Button, { size: "sm", icon: "refresh", loading: busyId === t.id, disabled: !!busyId, onClick: () => retry(t) }, "重试") : /* @__PURE__ */ h("span", { className: "xs-small xs-muted" }, "无需重试")));
    }))), /* @__PURE__ */ h(
      Pagination,
      {
        page: taskFilter.page,
        pageSize: 10,
        total: taskTotal,
        onChange: (p) => setTaskFilter((f) => ({ ...f, page: p })),
        label: "任务日志分页"
      }
    ))
  ), /* @__PURE__ */ h(
    ScheduleModal,
    {
      modal,
      ctx,
      onClose: () => setModal(null),
      onDone: () => {
        setModal(null);
        refresh();
      }
    }
  ));
}
function AuditDrawer({ item, onClose }) {
  const a = item || {};
  return /* @__PURE__ */ h(
    Drawer,
    {
      open: !!item,
      title: "审计事件详情",
      subtitle: a.action ? `${a.action} · ${a.result || ""}` : "",
      size: "md",
      icon: "shield",
      onClose,
      footer: /* @__PURE__ */ h(Fragment, null, a.trace_id ? /* @__PURE__ */ h(CopyText, { text: a.trace_id, label: "复制 trace_id" }) : null, /* @__PURE__ */ h(Button, { onClick: onClose }, "关闭"))
    },
    !item ? null : /* @__PURE__ */ h("div", { className: "xs-stack xs-stack--sm" }, /* @__PURE__ */ h(Notice, { tone: a.result === "failed" || a.result === "denied" ? "warning" : "info" }, "审计记录为追加式只读；详情已二次脱敏，不包含密钥。导出审计本身也会写入审计。"), /* @__PURE__ */ h(
      DetailList,
      {
        columns: 2,
        items: [
          { label: "时间", value: fmtDateTime(a.created_at) },
          { label: "结果", value: a.result || "—" },
          { label: "操作人", value: `${a.actor_name || "系统"}${a.actor_role ? `（${a.actor_role}）` : ""}` },
          { label: "操作人 ID", value: a.actor_id || "—" },
          { label: "动作", value: a.action || "—" },
          { label: "对象类型", value: a.object_type || "—" },
          { label: "对象 ID", value: a.object_id || "—" },
          { label: "对象版本", value: a.object_version || "—" },
          { label: "trace_id", value: a.trace_id || "—", wide: true },
          { label: "摘要", value: a.summary || "—", wide: true }
        ]
      }
    ), /* @__PURE__ */ h("div", null, /* @__PURE__ */ h("div", { className: "xs-subsection__title" }, "详情（脱敏 JSON）"), /* @__PURE__ */ h("pre", { className: "xs-pre" }, JSON.stringify(a.detail || {}, null, 2))))
  );
}
function AuditSection({ ctx }) {
  const empty = { action: "", object_type: "", trace_id: "", result: "", date_from: "", date_to: "", page: 1 };
  const [draft, setDraft] = (0, import_react14.useState)(empty);
  const [applied, setApplied] = (0, import_react14.useState)(empty);
  const [detail, setDetail] = (0, import_react14.useState)(null);
  const [exportBusy, setExportBusy] = (0, import_react14.useState)(false);
  const [exportError, setExportError] = (0, import_react14.useState)(null);
  const res = useResource(
    () => api.audit({
      action: applied.action || void 0,
      object_type: applied.object_type || void 0,
      trace_id: applied.trace_id || void 0,
      result: applied.result || void 0,
      date_from: applied.date_from || void 0,
      date_to: applied.date_to || void 0,
      page: applied.page,
      page_size: 20
    }),
    [applied.action, applied.object_type, applied.trace_id, applied.result, applied.date_from, applied.date_to, applied.page, ctx.pageNonce]
  );
  const items = listOf(res.data);
  const total = totalOf(res.data, items);
  const apply2 = () => {
    if (draft.date_from && draft.date_to && draft.date_from > draft.date_to) {
      ctx.toast("warning", "开始日期不能晚于结束日期");
      return;
    }
    setApplied({ ...draft, page: 1 });
  };
  const reset = () => {
    setDraft(empty);
    setApplied(empty);
  };
  const hasFilters = !!(applied.action || applied.object_type || applied.trace_id || applied.result || applied.date_from || applied.date_to);
  const exportCsv = async () => {
    if (exportBusy) return;
    setExportBusy(true);
    setExportError(null);
    try {
      const res2 = await api.auditExport({
        action: applied.action || void 0,
        object_type: applied.object_type || void 0,
        trace_id: applied.trace_id || void 0,
        result: applied.result || void 0,
        date_from: applied.date_from || void 0,
        date_to: applied.date_to || void 0
      });
      const count = res2.response && res2.response.headers ? res2.response.headers.get("x-export-count") : "";
      const truncated = res2.response && res2.response.headers ? res2.response.headers.get("x-export-truncated") : "";
      const stamp = fmtDateTime(/* @__PURE__ */ new Date()).replace(/[^0-9]/g, "");
      saveBlob(res2.blob, `audit-${stamp}.csv`);
      ctx.toast(truncated === "true" ? "warning" : "success", `已导出审计记录${count ? ` ${count} 条` : ""}${truncated === "true" ? "（单次导出上限 5000 条，已截断；可按时间缩小范围）" : ""}；导出动作本身已写入审计`);
    } catch (e) {
      setExportError(e);
      ctx.toast("error", `导出失败：${errorText(e)}`, { error: e });
    } finally {
      setExportBusy(false);
    }
  };
  const resultTone = (r) => r === "success" ? "success" : r === "failed" ? "danger" : r === "denied" ? "warning" : r === "conflict" ? "warning" : "neutral";
  return /* @__PURE__ */ h("div", { className: "xs-stack" }, /* @__PURE__ */ h(
    Card,
    {
      title: "审计日志",
      subtitle: "只读追加式；支持按动作/对象/trace/结果/日期筛选。导出 CSV 使用当前账号权限并写入审计（导出的也是审计事实）。",
      actions: /* @__PURE__ */ h(Button, { variant: "primary", icon: "download", loading: exportBusy, disabled: exportBusy, onClick: exportCsv, title: "导出当前筛选条件下的审计记录（最多 5000 条）" }, "导出 CSV（当前筛选）")
    },
    /* @__PURE__ */ h("div", { className: "xs-filterbar", role: "search", "aria-label": "筛选审计日志" }, /* @__PURE__ */ h("div", { className: "xs-filterbar__item" }, /* @__PURE__ */ h("label", { htmlFor: "xs-au-action" }, "动作"), /* @__PURE__ */ h(Input, { id: "xs-au-action", value: draft.action, onChange: (e) => setDraft((d) => ({ ...d, action: e.target.value })), placeholder: "如 customer.created" })), /* @__PURE__ */ h("div", { className: "xs-filterbar__item" }, /* @__PURE__ */ h("label", { htmlFor: "xs-au-object" }, "对象类型"), /* @__PURE__ */ h(Input, { id: "xs-au-object", value: draft.object_type, onChange: (e) => setDraft((d) => ({ ...d, object_type: e.target.value })), placeholder: "如 customer / scheme" })), /* @__PURE__ */ h("div", { className: "xs-filterbar__item" }, /* @__PURE__ */ h("label", { htmlFor: "xs-au-trace" }, "trace ID"), /* @__PURE__ */ h(Input, { id: "xs-au-trace", value: draft.trace_id, onChange: (e) => setDraft((d) => ({ ...d, trace_id: e.target.value })), placeholder: "精确或前缀匹配" })), /* @__PURE__ */ h("div", { className: "xs-filterbar__item" }, /* @__PURE__ */ h("label", { htmlFor: "xs-au-result" }, "结果"), /* @__PURE__ */ h(Select, { id: "xs-au-result", value: draft.result, onChange: (e) => setDraft((d) => ({ ...d, result: e.target.value })) }, AUDIT_RESULT_OPTIONS.map((r) => /* @__PURE__ */ h("option", { key: r, value: r }, r === "" ? "全部结果" : r)))), /* @__PURE__ */ h("div", { className: "xs-filterbar__item" }, /* @__PURE__ */ h("label", { htmlFor: "xs-au-from" }, "开始日期"), /* @__PURE__ */ h(Input, { id: "xs-au-from", type: "date", value: draft.date_from, onChange: (e) => setDraft((d) => ({ ...d, date_from: e.target.value })) })), /* @__PURE__ */ h("div", { className: "xs-filterbar__item" }, /* @__PURE__ */ h("label", { htmlFor: "xs-au-to" }, "结束日期"), /* @__PURE__ */ h(Input, { id: "xs-au-to", type: "date", value: draft.date_to, onChange: (e) => setDraft((d) => ({ ...d, date_to: e.target.value })) })), /* @__PURE__ */ h("div", { className: "xs-filterbar__actions" }, /* @__PURE__ */ h(Button, { variant: "primary", icon: "search", onClick: apply2 }, "查询"), /* @__PURE__ */ h(Button, { icon: "refresh", onClick: reset, disabled: !hasFilters && !draft.action && !draft.object_type && !draft.trace_id && !draft.result && !draft.date_from && !draft.date_to }, "清除筛选"))),
    exportError ? /* @__PURE__ */ h("div", { style: { marginBottom: 10 } }, /* @__PURE__ */ h(Notice, { tone: "danger", title: "导出失败" }, errorText(exportError), exportMetaSafe(exportError))) : null,
    res.error && !res.data ? /* @__PURE__ */ h(ErrorState, { error: res.error, title: "审计日志加载失败", onRetry: res.reload }) : res.loading && !res.data ? /* @__PURE__ */ h(LoadingBlock, { label: "正在加载审计日志", rows: 5 }) : !items.length ? /* @__PURE__ */ h(
      EmptyState2,
      {
        icon: "shield",
        title: hasFilters ? "没有符合条件的审计记录" : "暂无审计记录",
        description: hasFilters ? "可调整动作/对象/trace/日期条件，或清除筛选查看全部。" : "关键写操作、权限拒绝、配置与导出动作都会写入审计。",
        action: hasFilters ? /* @__PURE__ */ h(Button, { variant: "primary", icon: "refresh", onClick: reset }, "清除筛选") : null,
        compact: true
      }
    ) : /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h("div", { className: "xs-row xs-row--between", style: { marginBottom: 8 } }, /* @__PURE__ */ h("span", { className: "xs-filter-count" }, "共 ", total, " 条审计事件 · 第 ", applied.page, " / ", Math.max(1, Math.ceil(total / 20)), " 页"), res.loading ? /* @__PURE__ */ h("span", { className: "xs-row xs-row--tight xs-small xs-muted", role: "status" }, /* @__PURE__ */ h(Skeleton, { width: 56, height: 10 }), " 更新中…") : null), /* @__PURE__ */ h(TableWrap, { label: "审计日志" }, /* @__PURE__ */ h("thead", null, /* @__PURE__ */ h("tr", null, /* @__PURE__ */ h(Th, null, "时间"), /* @__PURE__ */ h(Th, null, "操作人"), /* @__PURE__ */ h(Th, null, "动作"), /* @__PURE__ */ h(Th, null, "对象"), /* @__PURE__ */ h(Th, null, "结果"), /* @__PURE__ */ h(Th, null, "摘要"), /* @__PURE__ */ h(Th, null, "trace"), /* @__PURE__ */ h(Th, null, "操作"))), /* @__PURE__ */ h("tbody", null, items.map((a) => /* @__PURE__ */ h("tr", { key: a.id }, /* @__PURE__ */ h("td", { className: "xs-nowrap" }, /* @__PURE__ */ h("div", null, fmtDateTime(a.created_at)), /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, fmtRelative(a.created_at))), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("div", null, a.actor_name || "系统"), /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, a.actor_role || "—")), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("span", { className: "xs-code" }, a.action)), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h("div", null, a.object_type || "—"), /* @__PURE__ */ h("div", { className: "xs-small xs-muted xs-mono" }, a.object_id || "", a.object_version ? ` · v${a.object_version}` : "")), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h(Badge, { tone: resultTone(a.result) }, a.result || "—")), /* @__PURE__ */ h("td", { style: { minWidth: 180 } }, /* @__PURE__ */ h("div", { className: "xs-small xs-clamp-2", title: a.summary || "" }, a.summary || "—")), /* @__PURE__ */ h("td", null, a.trace_id ? /* @__PURE__ */ h("span", { className: "xs-small xs-mono", title: a.trace_id }, String(a.trace_id).slice(0, 14), "…") : "—"), /* @__PURE__ */ h("td", null, /* @__PURE__ */ h(Button, { size: "sm", variant: "secondary", icon: "eye", onClick: () => setDetail(a) }, "详情")))))), /* @__PURE__ */ h(Pagination, { page: applied.page, pageSize: 20, total, onChange: (p) => setApplied((f) => ({ ...f, page: p })), label: "审计日志分页" }))
  ), /* @__PURE__ */ h(AuditDrawer, { item: detail, onClose: () => setDetail(null) }));
}
function exportMetaSafe(error) {
  return errorMeta(error) ? /* @__PURE__ */ h("div", { className: "xs-small xs-mono" }, errorMeta(error)) : null;
}
function buildConfigState(data) {
  const g = data && data.groups || {};
  const conn = data && data.connectors || {};
  const w = conn.weknora || {};
  const form = {
    organization: {
      tenant_name: (g.organization || {}).tenant_name || "",
      timezone: (g.organization || {}).timezone || "Asia/Shanghai",
      locale: (g.organization || {}).locale || "zh-CN",
      units: (g.organization || {}).units || "SI",
      report_footer: (g.organization || {}).report_footer || "",
      demo_banner: (g.organization || {}).demo_banner !== false
    },
    models: {
      mode: (g.models || {}).mode || "guided",
      text_model: (g.models || {}).text_model || "",
      vision_model: (g.models || {}).vision_model || "",
      embedding_model: (g.models || {}).embedding_model || "",
      rerank_model: (g.models || {}).rerank_model || "",
      temperature: (g.models || {}).temperature ?? 0.2,
      timeout_s: (g.models || {}).timeout_s ?? 30,
      max_retries: (g.models || {}).max_retries ?? 2,
      note: (g.models || {}).note || ""
    },
    tools: {
      enabled: Array.isArray((g.tools || {}).enabled) ? [...g.tools.enabled] : [],
      timeout_s: (g.tools || {}).timeout_s ?? 20,
      max_retries: (g.tools || {}).max_retries ?? 2,
      budget_note: (g.tools || {}).budget_note || ""
    },
    notifications: {
      in_app: (g.notifications || {}).in_app !== false,
      email_enabled: !!(g.notifications || {}).email_enabled,
      email_recipients: Array.isArray((g.notifications || {}).email_recipients) ? (g.notifications || {}).email_recipients.join(", ") : "",
      im_enabled: !!(g.notifications || {}).im_enabled,
      im_webhook: (g.notifications || {}).im_webhook || "",
      minimal_content: (g.notifications || {}).minimal_content !== false
    },
    security: {
      audit_retention_days: (g.security || {}).audit_retention_days ?? 365,
      session_timeout_minutes: (g.security || {}).session_timeout_minutes ?? 480,
      upload_max_mb: (g.security || {}).upload_max_mb ?? 50,
      import_sync_max_rows: (g.security || {}).import_sync_max_rows ?? 500,
      import_sync_max_bytes: (g.security || {}).import_sync_max_bytes ?? 5242880
    },
    approvals: {
      g0_required: (g.approvals || {}).g0_required !== false,
      g1_required: (g.approvals || {}).g1_required !== false,
      g2_required: (g.approvals || {}).g2_required !== false,
      two_person_high_risk_knowledge: (g.approvals || {}).two_person_high_risk_knowledge !== false,
      two_person_master_data: (g.approvals || {}).two_person_master_data !== false
    }
  };
  const wk = {
    enabled: w.enabled !== false,
    base_url: w.base_url || "",
    kb_id: w.kb_id || "",
    mcp_endpoint: w.mcp_endpoint || "",
    top_k: w.top_k ?? 5,
    timeout_s: w.timeout_s ?? 5,
    retrieval_mode: w.retrieval_mode || "hybrid",
    api_key: "",
    clear_secret: false,
    api_key_masked: w.api_key_masked || "",
    api_key_saved: !!w.api_key_saved,
    configured: !!w.configured,
    last_test_status: w.last_test_status || "unknown",
    last_test_message: w.last_test_message || "",
    last_tested_at: w.last_tested_at || null
  };
  return { form, wk };
}
function SettingsPage({ ctx }) {
  const defaults = (0, import_react14.useMemo)(() => ({ tab: "org" }), []);
  const [query, setQuery] = useQueryParams(defaults, ctx.route, "/settings");
  const tab = normalizeTab2(query.tab || ctx.route.query.tab);
  const setTab = (id) => setQuery({ tab: id }, { resetPage: false });
  const configRes = useResource(() => api.config(), [ctx.pageNonce]);
  const bootConfig = configRes.data || null;
  const bootState = bootConfig ? buildConfigState(bootConfig) : null;
  const [cfg, setCfg] = (0, import_react14.useState)(bootConfig);
  const [form, setForm] = (0, import_react14.useState)(() => bootState ? bootState.form : null);
  const [wk, setWk] = (0, import_react14.useState)(() => bootState ? bootState.wk : null);
  const [saveBusy, setSaveBusy] = (0, import_react14.useState)("");
  const [saveError, setSaveError] = (0, import_react14.useState)(null);
  const [testBusy, setTestBusy] = (0, import_react14.useState)("");
  const [testResult, setTestResult] = (0, import_react14.useState)(null);
  const [testError, setTestError] = (0, import_react14.useState)(null);
  const [usersTick, setUsersTick] = (0, import_react14.useState)(0);
  const initedRef = (0, import_react14.useRef)(false);
  const initFromConfig = (0, import_react14.useCallback)((data) => {
    const built = buildConfigState(data);
    setForm(built.form);
    setWk(built.wk);
  }, []);
  (0, import_react14.useEffect)(() => {
    if (configRes.data) {
      setCfg(configRes.data);
      initFromConfig(configRes.data);
      initedRef.current = true;
    }
  }, [configRes.data, initFromConfig]);
  const reloadConfig = () => {
    setSaveError(null);
    configRes.reload();
  };
  const setGroup = (group, key, value) => {
    setForm((f) => f ? { ...f, [group]: { ...f[group], [key]: value } } : f);
  };
  const setWkField = (key, value) => {
    setWk((w) => ({ ...w, [key]: value }));
    if (key === "api_key" && value) setWk((w) => ({ ...w, clear_secret: false }));
  };
  const handleSaved = (res, okMsg) => {
    if (res) {
      setCfg(res);
      const w = (res.connectors || {}).weknora || null;
      if (w) {
        setWk((cur) => ({
          ...cur,
          api_key: "",
          clear_secret: false,
          api_key_masked: w.api_key_masked || "",
          api_key_saved: !!w.api_key_saved,
          base_url: cur && cur.base_url !== void 0 ? cur.base_url : w.base_url || "",
          enabled: cur ? cur.enabled : w.enabled,
          kb_id: cur ? cur.kb_id : w.kb_id || "",
          mcp_endpoint: cur ? cur.mcp_endpoint : w.mcp_endpoint || "",
          top_k: cur ? cur.top_k : w.top_k,
          timeout_s: cur ? cur.timeout_s : w.timeout_s,
          retrieval_mode: cur ? cur.retrieval_mode : w.retrieval_mode,
          configured: !!w.configured,
          last_test_status: w.last_test_status || cur.last_test_status,
          last_test_message: w.last_test_message || cur.last_test_message,
          last_tested_at: w.last_tested_at || cur.last_tested_at
        }));
      }
      if (ctx.reloadMe) ctx.reloadMe();
    }
    setSaveError(null);
    setSaveBusy("");
    setTestResult(null);
    ctx.toast("success", okMsg || `配置已保存${res && (res.version_no || res.version) ? `（v${res.version_no || res.version}）` : ""}；变更即时生效并已写入审计`);
  };
  const saveGroups = async (names, opts = {}) => {
    if (!form || !cfg || saveBusy) return;
    const errs = [];
    if (names.includes("organization")) {
      if (!form.organization.tenant_name.trim()) errs.push("租户名称必填");
      if (!form.organization.timezone) errs.push("时区必填");
      if (!form.organization.locale.trim()) errs.push("语言/区域必填");
      if (!form.organization.units.trim()) errs.push("单位制必填");
    }
    if (names.includes("models")) {
      const t = Number(form.models.temperature);
      if (isNaN(t) || t < 0 || t > 2) errs.push("temperature 需在 0–2 之间");
      if (isNaN(Number(form.models.timeout_s)) || Number(form.models.timeout_s) < 0.1 || Number(form.models.timeout_s) > 600) errs.push("模型超时需在 0.1–600 秒之间");
      const r = Number(form.models.max_retries);
      if (isNaN(r) || r < 0 || r > 10) errs.push("模型最大重试需为 0–10 的整数");
      if (form.models.mode === "llm" && !form.models.text_model.trim()) errs.push("模式为 LLM 增强时请填写文本模型名称（环境变量需已配置模型网关）");
    }
    if (names.includes("tools")) {
      if (isNaN(Number(form.tools.timeout_s)) || Number(form.tools.timeout_s) < 0.1 || Number(form.tools.timeout_s) > 600) errs.push("工具超时需在 0.1–600 秒之间");
      const r = Number(form.tools.max_retries);
      if (isNaN(r) || r < 0 || r > 10) errs.push("工具最大重试需为 0–10 的整数");
    }
    if (names.includes("notifications")) {
      if (form.notifications.email_enabled) {
        const recips = form.notifications.email_recipients.split(/[,，;；\s]+/).map((x) => x.trim()).filter(Boolean);
        if (!recips.length) errs.push("启用邮件通知时至少填写一个收件邮箱");
        const bad = recips.find((x) => !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(x));
        if (bad) errs.push(`收件邮箱格式不正确：${bad}`);
      }
      if (form.notifications.im_enabled && form.notifications.im_webhook && !/^https?:\/\/[^\s]+$/i.test(form.notifications.im_webhook.trim())) errs.push("IM Webhook 需为 http(s) URL");
      if (form.notifications.im_enabled && !form.notifications.im_webhook.trim()) errs.push("启用 IM 通知时请填写 Webhook 地址");
    }
    if (names.includes("security")) {
      const sec = form.security;
      if (!(Number(sec.audit_retention_days) >= 1 && Number(sec.audit_retention_days) <= 3650)) errs.push("审计保留天数需为 1–3650");
      if (!(Number(sec.session_timeout_minutes) >= 5 && Number(sec.session_timeout_minutes) <= 10080)) errs.push("会话超时需为 5–10080 分钟");
      if (!(Number(sec.upload_max_mb) >= 1 && Number(sec.upload_max_mb) <= 1024)) errs.push("上传上限需为 1–1024 MB");
      if (!(Number(sec.import_sync_max_rows) >= 1 && Number(sec.import_sync_max_rows) <= 1e5)) errs.push("导入同步行数阈值需为 1–100000");
      if (!(Number(sec.import_sync_max_bytes) >= 1)) errs.push("导入同步大小阈值需大于 0");
    }
    if (errs.length) {
      setSaveError({ _local: true, message: errs.join("；") });
      return;
    }
    setSaveBusy(names.join(","));
    setSaveError(null);
    try {
      const groups = {};
      if (names.includes("organization")) {
        groups.organization = {
          tenant_name: form.organization.tenant_name.trim(),
          timezone: form.organization.timezone,
          locale: form.organization.locale.trim(),
          units: form.organization.units.trim(),
          report_footer: form.organization.report_footer || "",
          demo_banner: !!form.organization.demo_banner
        };
      }
      if (names.includes("models")) {
        groups.models = {
          mode: form.models.mode,
          text_model: form.models.text_model.trim(),
          vision_model: form.models.vision_model.trim(),
          embedding_model: form.models.embedding_model.trim(),
          rerank_model: form.models.rerank_model.trim(),
          temperature: Number(form.models.temperature),
          timeout_s: Number(form.models.timeout_s),
          max_retries: Math.round(Number(form.models.max_retries))
        };
      }
      if (names.includes("tools")) {
        groups.tools = {
          enabled: form.tools.enabled.filter((x) => TOOL_OPTIONS.some(([k]) => k === x) || x),
          timeout_s: Number(form.tools.timeout_s),
          max_retries: Math.round(Number(form.tools.max_retries)),
          budget_note: form.tools.budget_note || ""
        };
      }
      if (names.includes("notifications")) {
        groups.notifications = {
          in_app: !!form.notifications.in_app,
          email_enabled: !!form.notifications.email_enabled,
          email_recipients: form.notifications.email_recipients.split(/[,，;；\s]+/).map((x) => x.trim()).filter(Boolean),
          im_enabled: !!form.notifications.im_enabled,
          im_webhook: form.notifications.im_webhook.trim(),
          minimal_content: !!form.notifications.minimal_content
        };
      }
      if (names.includes("security")) {
        groups.security = {
          audit_retention_days: Math.round(Number(form.security.audit_retention_days)),
          session_timeout_minutes: Math.round(Number(form.security.session_timeout_minutes)),
          upload_max_mb: Math.round(Number(form.security.upload_max_mb)),
          import_sync_max_rows: Math.round(Number(form.security.import_sync_max_rows)),
          import_sync_max_bytes: Math.round(Number(form.security.import_sync_max_bytes))
        };
      }
      if (names.includes("approvals")) {
        groups.approvals = { ...form.approvals };
      }
      const res = await api.saveConfig({ groups, expected_version: cfg.version_no ?? cfg.version ?? 1 });
      handleSaved(res, opts.okMsg);
    } catch (e) {
      setSaveError(e);
      setSaveBusy("");
      if (e && e.status === 409) ctx.toast("warning", "配置已被他人更新，版本冲突；未写入任何变更");
      else ctx.toast("error", `保存配置失败：${errorText(e)}`, { error: e });
    }
  };
  const saveWeKnora = async () => {
    if (!wk || !cfg || saveBusy) return;
    const errs = [];
    if (wk.base_url && !/^https?:\/\/[^\s]+$/i.test(wk.base_url.trim())) errs.push("WeKnora 地址需为 http(s) URL");
    if (wk.mcp_endpoint && !/^https?:\/\/[^\s]+$/i.test(wk.mcp_endpoint.trim())) errs.push("MCP 端点需为 http(s) URL");
    if (!(Number(wk.top_k) >= 1 && Number(wk.top_k) <= 50)) errs.push("top_k 需为 1–50 的整数");
    if (!(Number(wk.timeout_s) >= 0.1 && Number(wk.timeout_s) <= 300)) errs.push("超时需在 0.1–300 秒之间");
    if (wk.enabled && !wk.base_url.trim()) errs.push("启用 WeKnora 时需填写服务地址 base_url");
    if (errs.length) {
      setSaveError({ _local: true, message: errs.join("；") });
      return;
    }
    setSaveBusy("weknora");
    setSaveError(null);
    try {
      const payload = {
        enabled: !!wk.enabled,
        base_url: wk.base_url.trim(),
        kb_id: wk.kb_id.trim(),
        mcp_endpoint: wk.mcp_endpoint.trim(),
        top_k: Math.round(Number(wk.top_k)),
        timeout_s: Number(wk.timeout_s),
        retrieval_mode: wk.retrieval_mode
      };
      if (wk.api_key.trim()) payload.api_key = wk.api_key.trim();
      if (wk.clear_secret) payload.clear_secret = true;
      const res = await api.saveConfig({ connectors: { weknora: payload }, expected_version: cfg.version_no ?? cfg.version ?? 1 });
      handleSaved(res, `知识库连接配置已保存${res && (res.version_no || res.version) ? `（v${res.version_no || res.version}）` : ""}；密钥仅保存密文，不会回显明文`);
    } catch (e) {
      setSaveError(e);
      setSaveBusy("");
      if (e && e.status === 409) ctx.toast("warning", "配置已被他人更新，版本冲突；未写入任何变更");
      else ctx.toast("error", `保存连接配置失败：${errorText(e)}`, { error: e });
    }
  };
  const testConnector = async (kind) => {
    if (testBusy) return;
    setTestBusy(kind);
    setTestError(null);
    setTestResult(null);
    try {
      const res = await api.testConnector({ kind });
      setTestResult({ kind, ...res || {} });
      ctx.toast(res && res.ok ? "success" : "warning", res && res.ok ? `连接测试通过：${kind}` : `连接测试未通过：${kind}（${res && (res.message || res.status) || "请查看原因"}）`);
    } catch (e) {
      setTestError(e);
      ctx.toast("error", `连接测试失败：${errorText(e)}`, { error: e });
    } finally {
      setTestBusy("");
    }
  };
  if (configRes.loading && !cfg) {
    return /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(PageHeader, { eyebrow: "系统配置", title: "系统配置", description: "仅平台管理员可见；密钥只显示掩码，保存生成配置版本并写审计。" }), /* @__PURE__ */ h(Card, null, /* @__PURE__ */ h(LoadingBlock, { label: "正在加载系统配置", rows: 6 })));
  }
  if (configRes.error && !cfg) {
    return /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(PageHeader, { eyebrow: "系统配置", title: "系统配置", description: "仅平台管理员可见。" }), /* @__PURE__ */ h(ErrorState, { error: configRes.error, title: "系统配置加载失败", onRetry: configRes.reload }));
  }
  if (!cfg || !form || !wk) return null;
  const version = cfg.version_no ?? cfg.version ?? 1;
  const groupLabel = (id) => (TABS2.find((t) => t.id === id) || {}).label || id;
  const need = () => {
    if (tab === "org") return saveGroups(["organization", "security"]);
    if (tab === "models") return saveGroups(["models", "tools"]);
    return void 0;
  };
  return /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(
    PageHeader,
    {
      eyebrow: "系统配置",
      title: "系统配置",
      description: "配置当前租户的组织、安全、用户与角色、知识库连接、模型与工具、定时任务与通知审批；密钥仅以掩码展示。",
      actions: /* @__PURE__ */ h(Fragment, null, /* @__PURE__ */ h(Badge, { tone: "neutral", icon: "layers" }, "配置版本 v", version), /* @__PURE__ */ h(Button, { icon: "refresh", loading: configRes.loading, onClick: reloadConfig }, "重新加载配置"))
    }
  ), /* @__PURE__ */ h("div", { style: { marginBottom: 12 } }, /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "最近保存：", cfg.updated_at ? fmtDateTime(cfg.updated_at) : "—", cfg.updated_by ? ` · 操作人 ${cfg.updated_by}` : "", "。保存时携带 expected_version；如配置已被他人更新会返回 409，不会覆盖他人变更。")), /* @__PURE__ */ h(Tabs, { tabs: TABS2, active: tab, onChange: setTab, label: "系统配置分组" }), saveError && saveError._local ? /* @__PURE__ */ h("div", { style: { marginBottom: 12 } }, /* @__PURE__ */ h(Notice, { tone: "warning" }, saveError.message)) : null, tab === "org" ? /* @__PURE__ */ h("div", { className: "xs-stack" }, /* @__PURE__ */ h(Card, { title: "组织与显示", subtitle: "组织名称用于页面、报告与审计标识；时区/区域影响日期展示与调度解释。" }, /* @__PURE__ */ h("div", { className: "xs-form-grid" }, /* @__PURE__ */ h(Field, { label: "租户/组织名称", htmlFor: "xs-set-tenant", required: true, className: "xs-field--full" }, /* @__PURE__ */ h(Input, { id: "xs-set-tenant", value: form.organization.tenant_name, onChange: (e) => setGroup("organization", "tenant_name", e.target.value), placeholder: "例如：小塑 AI 演示租户" })), /* @__PURE__ */ h(Field, { label: "时区", htmlFor: "xs-set-tz", required: true, hint: "IANA 时区名，如 Asia/Shanghai" }, /* @__PURE__ */ h(Select, { id: "xs-set-tz", value: form.organization.timezone, onChange: (e) => setGroup("organization", "timezone", e.target.value) }, Array.from(new Set([...TZ_OPTIONS, form.organization.timezone].filter(Boolean))).map((tz) => /* @__PURE__ */ h("option", { key: tz, value: tz }, tz)))), /* @__PURE__ */ h(Field, { label: "语言 / 区域", htmlFor: "xs-set-locale", required: true }, /* @__PURE__ */ h(Select, { id: "xs-set-locale", value: form.organization.locale, onChange: (e) => setGroup("organization", "locale", e.target.value) }, Array.from(new Set(["zh-CN", "en-US", form.organization.locale].filter(Boolean))).map((l) => /* @__PURE__ */ h("option", { key: l, value: l }, l)))), /* @__PURE__ */ h(Field, { label: "单位制", htmlFor: "xs-set-units", required: true, hint: "展示单位偏好；物性校验仍按受控单位字典换算" }, /* @__PURE__ */ h(Select, { id: "xs-set-units", value: form.organization.units, onChange: (e) => setGroup("organization", "units", e.target.value) }, Array.from(new Set(["SI", "metric", "imperial", form.organization.units].filter(Boolean))).map((u) => /* @__PURE__ */ h("option", { key: u, value: u }, u)))), /* @__PURE__ */ h(Field, { label: "报告页脚 / 免责声明", htmlFor: "xs-set-footer", className: "xs-field--full", hint: "出现在 HTML 报告页脚；不得写“可量产保证”等误导性承诺" }, /* @__PURE__ */ h(Input, { id: "xs-set-footer", value: form.organization.report_footer, onChange: (e) => setGroup("organization", "report_footer", e.target.value), maxLength: 500 }))), /* @__PURE__ */ h("div", null, /* @__PURE__ */ h(Switch, { id: "xs-set-demo-banner", checked: !!form.organization.demo_banner, onChange: (v) => setGroup("organization", "demo_banner", v), label: "始终展示演示数据声明（演示数据 · 非生产配方）" }), /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, "演示数据声明同时出现在页头标识与页脚；正式环境可关闭横幅，但报告中的演示声明仍按数据来源展示。"))), /* @__PURE__ */ h(Card, { title: "安全与导入阈值", subtitle: "上传/导入限制与保留策略；改动影响所有用户与导入任务的分流阈值。" }, /* @__PURE__ */ h("div", { className: "xs-form-grid" }, /* @__PURE__ */ h(Field, { label: "审计保留天数", htmlFor: "xs-set-retention", hint: "1–3650 天；删除/归档策略由运维执行" }, /* @__PURE__ */ h(Input, { id: "xs-set-retention", type: "number", min: "1", max: "3650", value: form.security.audit_retention_days, onChange: (e) => setGroup("security", "audit_retention_days", e.target.value) })), /* @__PURE__ */ h(Field, { label: "会话超时（分钟）", htmlFor: "xs-set-session", hint: "5–10080 分钟；生产接入 OIDC 后生效" }, /* @__PURE__ */ h(Input, { id: "xs-set-session", type: "number", min: "5", max: "10080", value: form.security.session_timeout_minutes, onChange: (e) => setGroup("security", "session_timeout_minutes", e.target.value) })), /* @__PURE__ */ h(Field, { label: "单文件上传上限（MB）", htmlFor: "xs-set-upload", hint: "1–1024；知识、附件与导入文件共用" }, /* @__PURE__ */ h(Input, { id: "xs-set-upload", type: "number", min: "1", max: "1024", value: form.security.upload_max_mb, onChange: (e) => setGroup("security", "upload_max_mb", e.target.value) })), /* @__PURE__ */ h(Field, { label: "导入同步阈值（行数）", htmlFor: "xs-set-syncrows", hint: "超过即自动转异步任务（当前默认 500 行）" }, /* @__PURE__ */ h(Input, { id: "xs-set-syncrows", type: "number", min: "1", max: "100000", value: form.security.import_sync_max_rows, onChange: (e) => setGroup("security", "import_sync_max_rows", e.target.value) })), /* @__PURE__ */ h(Field, { label: "导入同步阈值（MB）", htmlFor: "xs-set-syncmb", hint: "按字节保存；显示为 MB（1 MB = 1048576 字节）" }, /* @__PURE__ */ h(
    Input,
    {
      id: "xs-set-syncmb",
      type: "number",
      min: "0.1",
      step: "0.5",
      value: Number((Number(form.security.import_sync_max_bytes) || 0) / 1048576).toFixed(1),
      onChange: (e) => {
        const mb = Number(e.target.value);
        setGroup("security", "import_sync_max_bytes", isNaN(mb) ? 0 : Math.round(mb * 1048576));
      }
    }
  )), /* @__PURE__ */ h(Field, { label: "阈值说明", htmlFor: "xs-set-threshold-note" }, /* @__PURE__ */ h(Input, { id: "xs-set-threshold-note", disabled: true, value: `行数 ≤ ${form.security.import_sync_max_rows} 且大小 ≤ ${fmtBytes(Math.round(Number(form.security.import_sync_max_bytes) || 0))} 时同步执行` }))), /* @__PURE__ */ h(SaveRow, { busy: saveBusy === "organization,security", error: saveError, onSave: () => saveGroups(["organization", "security"]), onReload: reloadConfig, note: "保存分组：组织与显示、安全与导入阈值。" }))) : null, tab === "users" ? /* @__PURE__ */ h(UsersTab, { ctx, reloadTick: usersTick }) : null, tab === "knowledge" ? /* @__PURE__ */ h("div", { className: "xs-stack" }, /* @__PURE__ */ h(
    Card,
    {
      title: "WeKnora / MCP 连接",
      subtitle: "密钥仅保存在服务端密文；页面只显示掩码与“已保存”。连接失败/不可用时保留旧有效配置并显式降级为本地证据。"
    },
    /* @__PURE__ */ h("div", { className: "xs-stack xs-stack--sm" }, /* @__PURE__ */ h(Notice, { tone: "warning", title: "密钥安全" }, "已保存密钥：", wk.api_key_saved ? /* @__PURE__ */ h("span", { className: "xs-mono" }, wk.api_key_masked || "••••••••") : "未保存", "。", wk.api_key_saved ? "页面不提供“查看明文”；此处只展示掩码。" : "未设置 API Key；如 WeKnora 需要认证请填写。", wk.last_tested_at ? ` 最近测试：${wk.last_test_status} · ${fmtDateTime(wk.last_tested_at)}` : ""), /* @__PURE__ */ h("div", { className: "xs-form-grid" }, /* @__PURE__ */ h(Field, { label: "连接地址（base_url）", htmlFor: "xs-wk-url", hint: "仅服务端适配器访问；前端不直连。留空并保存=清除地址（自动降级本地证据）" }, /* @__PURE__ */ h(Input, { id: "xs-wk-url", value: wk.base_url, onChange: (e) => setWkField("base_url", e.target.value), placeholder: "https://weknora.example.com", inputMode: "url" })), /* @__PURE__ */ h(Field, { label: "知识库 ID（kb_id）", htmlFor: "xs-wk-kb" }, /* @__PURE__ */ h(Input, { id: "xs-wk-kb", value: wk.kb_id, onChange: (e) => setWkField("kb_id", e.target.value), placeholder: "WeKnora 知识库标识" })), /* @__PURE__ */ h(Field, { label: "API Key（写入后仅显示掩码）", htmlFor: "xs-wk-key", hint: "留空表示保持已保存密钥不变；不会回显明文，也不会写入浏览器缓存" }, /* @__PURE__ */ h(Input, { id: "xs-wk-key", type: "password", autoComplete: "new-password", value: wk.api_key, onChange: (e) => setWkField("api_key", e.target.value), placeholder: wk.api_key_saved ? "已保存（••••••••），留空保持不变" : "尚未保存密钥" })), /* @__PURE__ */ h(Field, { label: "MCP 端点（可选，只读工具白名单）", htmlFor: "xs-wk-mcp", hint: "仅允许只读检索/文档读取工具；认证仅服务端" }, /* @__PURE__ */ h(Input, { id: "xs-wk-mcp", value: wk.mcp_endpoint, onChange: (e) => setWkField("mcp_endpoint", e.target.value), placeholder: "https://weknora.example.com/mcp", inputMode: "url" })), /* @__PURE__ */ h(Field, { label: "检索 Top-K", htmlFor: "xs-wk-topk", hint: "1–50；合并本地/远端后截断" }, /* @__PURE__ */ h(Input, { id: "xs-wk-topk", type: "number", min: "1", max: "50", value: wk.top_k, onChange: (e) => setWkField("top_k", e.target.value) })), /* @__PURE__ */ h(Field, { label: "超时（秒）", htmlFor: "xs-wk-timeout", hint: "0.1–300 秒；超时/失败自动降级本地证据" }, /* @__PURE__ */ h(Input, { id: "xs-wk-timeout", type: "number", min: "0.1", max: "300", step: "0.5", value: wk.timeout_s, onChange: (e) => setWkField("timeout_s", e.target.value) })), /* @__PURE__ */ h(Field, { label: "检索模式", htmlFor: "xs-wk-mode", hint: "hybrid 混合 / vector 向量 / keyword 关键词；含本地与远端合并/降级" }, /* @__PURE__ */ h(Select, { id: "xs-wk-mode", value: wk.retrieval_mode, onChange: (e) => setWkField("retrieval_mode", e.target.value) }, /* @__PURE__ */ h("option", { value: "hybrid" }, "hybrid（混合）"), /* @__PURE__ */ h("option", { value: "vector" }, "vector（向量）"), /* @__PURE__ */ h("option", { value: "keyword" }, "keyword（关键词）"))), /* @__PURE__ */ h(Field, { label: "启用 / 清除密钥", htmlFor: "xs-wk-enabled" }, /* @__PURE__ */ h("div", { className: "xs-col xs-col--tight" }, /* @__PURE__ */ h(Switch, { id: "xs-wk-enabled", checked: !!wk.enabled, onChange: (v) => setWkField("enabled", v), label: "启用 WeKnora 连接（停用即本地证据）" }), /* @__PURE__ */ h(
      Checkbox2,
      {
        id: "xs-wk-clear",
        checked: !!wk.clear_secret,
        disabled: !!wk.api_key,
        onChange: (v) => setWkField("clear_secret", v),
        label: "清除已保存的 API Key",
        hint: wk.api_key ? "已填写新 Key，不能同时清除；保存后将替换为新 Key" : "勾选后保存会清除服务端密文；不会影响其他配置"
      }
    )))), /* @__PURE__ */ h("div", { className: "xs-row" }, /* @__PURE__ */ h(Button, { variant: "primary", icon: "check", loading: saveBusy === "weknora", disabled: !!saveBusy, onClick: saveWeKnora }, "保存连接配置"), /* @__PURE__ */ h(Button, { icon: "bolt", loading: testBusy === "weknora", disabled: !!testBusy, onClick: () => testConnector("weknora") }, "测试 WeKnora 连接"), /* @__PURE__ */ h("span", { className: "xs-small xs-muted" }, "测试使用", /* @__PURE__ */ h("strong", null, "已保存"), "配置，不保存表单；修改后请先保存再测试。失败不会覆盖旧有效配置。")), saveError && saveError._local ? /* @__PURE__ */ h(Notice, { tone: "warning" }, saveError.message) : null, saveError && !saveError._local ? /* @__PURE__ */ h(Notice, { tone: saveError.status === 409 ? "warning" : "danger", title: saveError.status === 409 ? "配置版本冲突，未写入任何变更" : "保存失败", action: saveError.status === 409 ? /* @__PURE__ */ h(Button, { size: "sm", icon: "refresh", onClick: reloadConfig }, "重新加载最新配置") : null }, errorText(saveError), errorMeta(saveError) ? /* @__PURE__ */ h("div", { className: "xs-small xs-mono", style: { marginTop: 4 } }, errorMeta(saveError)) : null) : null, testError ? /* @__PURE__ */ h(ErrorState, { error: testError, title: "连接测试请求失败", compact: true, onRetry: () => testConnector("weknora") }) : null, testResult && testResult.kind === "weknora" ? /* @__PURE__ */ h(
      Notice,
      {
        tone: testResult.ok ? "success" : "warning",
        title: /* @__PURE__ */ h("span", { className: "xs-row xs-row--tight" }, /* @__PURE__ */ h("span", null, "WeKnora 连接测试结果"), /* @__PURE__ */ h(Badge, { tone: testResult.ok ? "success" : "warning" }, testResult.status || (testResult.ok ? "ok" : "failed")), testResult.reachable !== void 0 ? /* @__PURE__ */ h(Badge, { tone: testResult.reachable ? "success" : "danger" }, "可达 ", testResult.reachable ? "是" : "否") : null, testResult.authenticated !== void 0 ? /* @__PURE__ */ h(Badge, { tone: testResult.authenticated ? "success" : "warning" }, "认证 ", testResult.authenticated ? "成功" : "失败/未提供") : null),
        onClose: () => setTestResult(null)
      },
      /* @__PURE__ */ h("div", null, testResult.message || "—"),
      testResult.details ? /* @__PURE__ */ h("div", { className: "xs-small xs-mono", style: { marginTop: 4 } }, JSON.stringify(testResult.details)) : null,
      /* @__PURE__ */ h("div", { className: "xs-small xs-muted", style: { marginTop: 4 } }, "测试结果不包含密钥；失败时会保留旧有效配置并在检索时显式降级。")
    ) : null)
  ), /* @__PURE__ */ h(Card, { title: "其他连接器（只读环境变量配置）", subtitle: "模型网关与外部检索由部署环境变量提供；此处只能测试连通性，不能在前端写入密钥。" }, /* @__PURE__ */ h("div", { className: "xs-col xs-col--tight" }, [
    ["model_gateway", "模型网关", (cfg.connectors || {}).model_gateway || {}],
    ["external_search", "外部检索（R3）", (cfg.connectors || {}).external_search || {}]
  ].map(([k, label, c]) => /* @__PURE__ */ h("div", { className: "xs-row xs-row--between", key: k, style: { border: "1px solid var(--xs-color-border-subtle)", borderRadius: "var(--xs-radius-md)", padding: "10px 12px" } }, /* @__PURE__ */ h("div", { className: "xs-grow" }, /* @__PURE__ */ h("div", { className: "xs-strong" }, label, " ", /* @__PURE__ */ h(Badge, { tone: c.configured ? "success" : "neutral" }, c.configured ? "已配置" : "未配置"), c.api_key_saved ? /* @__PURE__ */ h("span", { className: "xs-tag xs-mono" }, c.api_key_masked || "••••••••") : null), /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, c.base_url || "—", c.model ? ` · 模型 ${c.model}` : "", c.note ? ` · ${c.note}` : "")), /* @__PURE__ */ h(Button, { size: "sm", icon: "bolt", loading: testBusy === k, disabled: !!testBusy, onClick: () => testConnector(k) }, "测试连接")))), testResult && testResult.kind !== "weknora" ? /* @__PURE__ */ h("div", { style: { marginTop: 10 } }, /* @__PURE__ */ h(Notice, { tone: testResult.ok ? "success" : "warning", title: `${testResult.kind === "model_gateway" ? "模型网关" : "外部检索"}测试：${testResult.status || (testResult.ok ? "ok" : "failed")}`, onClose: () => setTestResult(null) }, testResult.message || "—")) : null, /* @__PURE__ */ h("div", { className: "xs-small xs-muted", style: { marginTop: 8 } }, "WeKnora 未配置/连接失败时：检索显式降级为本地已发布证据（engine=local、degraded=true 并附原因）；R1/R2 结构化匹配不中断。"))) : null, tab === "models" ? /* @__PURE__ */ h("div", { className: "xs-stack" }, /* @__PURE__ */ h(Card, { title: "模型模式与路由", subtitle: "未配置模型网关时使用受引导的确定性生成；LLM 失败/超时会回落引导式，不伪造证据或数值。" }, (() => {
    const mg = (cfg.connectors || {}).model_gateway || {};
    return /* @__PURE__ */ h("div", { style: { marginBottom: 12 } }, /* @__PURE__ */ h(Notice, { tone: mg.configured ? "info" : "warning", title: mg.configured ? "模型网关已配置（环境变量）" : "模型网关未配置" }, mg.configured ? `网关地址 ${mg.base_url}${mg.model ? ` · 默认模型 ${mg.model}` : ""}；密钥掩码 ${mg.api_key_saved ? mg.api_key_masked || "••••••••" : "未提供"}。` : "未配置模型网关时使用受引导的确定性生成（mode=guided）；可选择“LLM 增强”但不会伪造模型结论，实际调用失败将回落引导式并标注 degraded。", /* @__PURE__ */ h("div", { style: { marginTop: 4 } }, "模型网关与 API Key 由部署环境变量配置；本页仅保存模式/模型名/参数。")));
  })(), /* @__PURE__ */ h("div", { className: "xs-form-grid" }, /* @__PURE__ */ h(Field, { label: "生成模式", htmlFor: "xs-set-mode", hint: "guided：受引导确定性生成；llm：在网关已配置时启用 LLM 增强（失败回落 guided）" }, /* @__PURE__ */ h(Select, { id: "xs-set-mode", value: form.models.mode, onChange: (e) => setGroup("models", "mode", e.target.value) }, /* @__PURE__ */ h("option", { value: "guided" }, "guided · 受引导确定性生成（默认）"), /* @__PURE__ */ h("option", { value: "llm" }, "llm · LLM 增强（需环境变量配置网关）"))), /* @__PURE__ */ h(Field, { label: "文本模型", htmlFor: "xs-set-textmodel", hint: "LLM 增强时使用；guided 模式可留空" }, /* @__PURE__ */ h(Input, { id: "xs-set-textmodel", value: form.models.text_model, onChange: (e) => setGroup("models", "text_model", e.target.value), placeholder: "例如 deepseek-chat" })), /* @__PURE__ */ h(Field, { label: "视觉模型（图片理解，可选）", htmlFor: "xs-set-visionmodel" }, /* @__PURE__ */ h(Input, { id: "xs-set-visionmodel", value: form.models.vision_model, onChange: (e) => setGroup("models", "vision_model", e.target.value), placeholder: "用于截图/图片字段提取（需网关支持）" })), /* @__PURE__ */ h(Field, { label: "Embedding 模型（可选）", htmlFor: "xs-set-embmodel" }, /* @__PURE__ */ h(Input, { id: "xs-set-embmodel", value: form.models.embedding_model, onChange: (e) => setGroup("models", "embedding_model", e.target.value), placeholder: "检索向量化（本地检索不依赖）" })), /* @__PURE__ */ h(Field, { label: "Rerank 模型（可选）", htmlFor: "xs-set-rerankmodel" }, /* @__PURE__ */ h(Input, { id: "xs-set-rerankmodel", value: form.models.rerank_model, onChange: (e) => setGroup("models", "rerank_model", e.target.value), placeholder: "召回重排（可选）" })), /* @__PURE__ */ h(Field, { label: "温度（0–2）", htmlFor: "xs-set-temp" }, /* @__PURE__ */ h(Input, { id: "xs-set-temp", type: "number", min: "0", max: "2", step: "0.1", value: form.models.temperature, onChange: (e) => setGroup("models", "temperature", e.target.value) })), /* @__PURE__ */ h(Field, { label: "模型超时（秒）", htmlFor: "xs-set-mtimeout", hint: "0.1–600 秒；超时后有限重试并回落引导式" }, /* @__PURE__ */ h(Input, { id: "xs-set-mtimeout", type: "number", min: "0.1", max: "600", step: "1", value: form.models.timeout_s, onChange: (e) => setGroup("models", "timeout_s", e.target.value) })), /* @__PURE__ */ h(Field, { label: "最大重试次数", htmlFor: "xs-set-mretry", hint: "0–10 次" }, /* @__PURE__ */ h(Input, { id: "xs-set-mretry", type: "number", min: "0", max: "10", value: form.models.max_retries, onChange: (e) => setGroup("models", "max_retries", e.target.value) }))), form.models.note ? /* @__PURE__ */ h("div", { className: "xs-small xs-muted", style: { marginBottom: 8 } }, "系统说明：", form.models.note) : null), /* @__PURE__ */ h(Card, { title: "工具与运行约束", subtitle: "确定性安全校验不可关闭；工具调用写运行账本。可启停辅助工具并设置超时/重试预算。" }, /* @__PURE__ */ h("div", { className: "xs-col xs-col--tight", style: { marginBottom: 12 } }, TOOL_OPTIONS.map(([key, label]) => {
    const checked = form.tools.enabled.includes(key);
    return /* @__PURE__ */ h(
      Checkbox2,
      {
        key,
        id: `xs-tool-${key}`,
        checked,
        onChange: (v) => setGroup("tools", "enabled", v ? Array.from(/* @__PURE__ */ new Set([...form.tools.enabled, key])) : form.tools.enabled.filter((x) => x !== key)),
        label,
        hint: ""
      }
    );
  }), form.tools.enabled.filter((x) => !TOOL_OPTIONS.some(([k]) => k === x)).map((x) => /* @__PURE__ */ h("span", { className: "xs-tag", key: x }, "额外工具：", x))), /* @__PURE__ */ h("div", { className: "xs-form-grid" }, /* @__PURE__ */ h(Field, { label: "工具超时（秒）", htmlFor: "xs-set-ttimeout", hint: "0.1–600 秒" }, /* @__PURE__ */ h(Input, { id: "xs-set-ttimeout", type: "number", min: "0.1", max: "600", step: "1", value: form.tools.timeout_s, onChange: (e) => setGroup("tools", "timeout_s", e.target.value) })), /* @__PURE__ */ h(Field, { label: "工具最大重试", htmlFor: "xs-set-tretry", hint: "0–10 次" }, /* @__PURE__ */ h(Input, { id: "xs-set-tretry", type: "number", min: "0", max: "10", value: form.tools.max_retries, onChange: (e) => setGroup("tools", "max_retries", e.target.value) })), /* @__PURE__ */ h(Field, { label: "预算/边界说明", htmlFor: "xs-set-toolsnote", className: "xs-field--full", hint: "仅说明性文本，记录在配置版本中" }, /* @__PURE__ */ h(Input, { id: "xs-set-toolsnote", value: form.tools.budget_note, onChange: (e) => setGroup("tools", "budget_note", e.target.value) }))), /* @__PURE__ */ h(SaveRow, { busy: saveBusy === "models,tools", error: saveError, onSave: () => saveGroups(["models", "tools"]), onReload: reloadConfig, note: "保存分组：模型模式与路由、工具与运行约束。" }))) : null, tab === "schedules" ? /* @__PURE__ */ h(SchedulesTab, { ctx, onChanged: () => setUsersTick((n) => n + 1) }) : null, tab === "governance" ? /* @__PURE__ */ h("div", { className: "xs-stack" }, /* @__PURE__ */ h(Card, { title: "通知设置", subtitle: "当前环境默认仅站内通知；邮件/IM 为可选适配，未接入时不会发送外部消息，通知正文最小化且不含敏感配方/密钥。" }, /* @__PURE__ */ h("div", { className: "xs-stack xs-stack--sm" }, /* @__PURE__ */ h("div", { className: "xs-col xs-col--tight" }, /* @__PURE__ */ h(Switch, { id: "xs-notif-inapp", checked: !!form.notifications.in_app, onChange: (v) => setGroup("notifications", "in_app", v), label: "站内通知（默认开启；待审/复核/驳回/到期/同步失败/导入完成或失败等）" }), /* @__PURE__ */ h(Switch, { id: "xs-notif-min", checked: !!form.notifications.minimal_content, onChange: (v) => setGroup("notifications", "minimal_content", v), label: "正文最小化（不包含敏感配方/密钥/客户隐私，仅摘要与链接）" })), /* @__PURE__ */ h("div", { className: "xs-form-grid" }, /* @__PURE__ */ h(Field, { label: "邮件通知", htmlFor: "xs-notif-email" }, /* @__PURE__ */ h(Switch, { id: "xs-notif-email", checked: !!form.notifications.email_enabled, onChange: (v) => setGroup("notifications", "email_enabled", v), label: "启用邮件通知（可选适配）" })), /* @__PURE__ */ h(Field, { label: "邮件收件人（逗号分隔）", htmlFor: "xs-notif-recips", hint: "启用邮件通知时必填；每项为合法邮箱" }, /* @__PURE__ */ h(Input, { id: "xs-notif-recips", value: form.notifications.email_recipients, disabled: !form.notifications.email_enabled, onChange: (e) => setGroup("notifications", "email_recipients", e.target.value), placeholder: "ops@example.com, pm@example.com" })), /* @__PURE__ */ h(Field, { label: "IM 通知", htmlFor: "xs-notif-im" }, /* @__PURE__ */ h(Switch, { id: "xs-notif-im", checked: !!form.notifications.im_enabled, onChange: (v) => setGroup("notifications", "im_enabled", v), label: "启用 IM Webhook（可选适配）" })), /* @__PURE__ */ h(Field, { label: "IM Webhook 地址", htmlFor: "xs-notif-webhook", hint: "仅 http(s)；启用时必填。未接入会降级为站内并留日志" }, /* @__PURE__ */ h(Input, { id: "xs-notif-webhook", value: form.notifications.im_webhook, disabled: !form.notifications.im_enabled, onChange: (e) => setGroup("notifications", "im_webhook", e.target.value), placeholder: "https://im.example.com/hook/…" }))), /* @__PURE__ */ h(Notice, { tone: "info" }, "当前环境默认仅站内通知。邮件/IM 适配未接入时会降级为站内通知并保留日志，不会假装已发送；通知列表在右上角铃铛查看。"), /* @__PURE__ */ h(SaveRow, { busy: saveBusy === "notifications", error: saveError, onSave: () => saveGroups(["notifications"]), onReload: reloadConfig, note: "保存分组：通知设置。" }))), /* @__PURE__ */ h(Card, { title: "审批与门禁", subtitle: "G0 基线、G1 方向确认、G2 工程复核/封存与双人审核门禁；关键变更写审计。" }, /* @__PURE__ */ h("div", { className: "xs-col xs-col--tight", style: { marginBottom: 10 } }, /* @__PURE__ */ h(Switch, { id: "xs-app-g0", checked: !!form.approvals.g0_required, onChange: (v) => setGroup("approvals", "g0_required", v), label: "启用 G0 基准确认门禁（建议保持开启；关闭后仍只允许有权限角色执行）" }), /* @__PURE__ */ h(Switch, { id: "xs-app-g1", checked: !!form.approvals.g1_required, onChange: (v) => setGroup("approvals", "g1_required", v), label: "启用 G1 方向确认门禁（不影响历史审批记录）" }), /* @__PURE__ */ h(Switch, { id: "xs-app-g2", checked: !!form.approvals.g2_required, onChange: (v) => setGroup("approvals", "g2_required", v), label: "启用 G2 工程复核/封存门禁" }), /* @__PURE__ */ h(Switch, { id: "xs-app-risk-k", checked: !!form.approvals.two_person_high_risk_knowledge, onChange: (v) => setGroup("approvals", "two_person_high_risk_knowledge", v), label: "高风险知识双人审核（审核人 ≠ 上传人）" }), /* @__PURE__ */ h(Switch, { id: "xs-app-risk-m", checked: !!form.approvals.two_person_master_data, onChange: (v) => setGroup("approvals", "two_person_master_data", v), label: "主数据双人审核（审核/发布人 ≠ 创建人）" })), /* @__PURE__ */ h(Notice, { tone: "warning" }, "G0/G1/G2 授权动作仅由人类 UI 触发并由服务端强制校验；Agent/工具不能代替人工批准。关闭门禁会降低流程约束并写审计，请谨慎操作。"), /* @__PURE__ */ h("div", { style: { marginTop: 10 } }, /* @__PURE__ */ h(SaveRow, { busy: saveBusy === "approvals", error: saveError, onSave: () => saveGroups(["approvals"]), onReload: reloadConfig, note: "保存分组：审批与门禁。" }))), /* @__PURE__ */ h(AuditSection, { ctx })) : null);
}

// plugins/xiaosu-workbench/client/src/App.jsx
var DEFAULT_USER2 = "user-admin";
var AppErrorBoundary = class extends import_react15.default.Component {
  constructor(props) {
    super(props);
    this.state = { error: null };
  }
  static getDerivedStateFromError(error) {
    return { error };
  }
  componentDidCatch(error) {
    try {
      console.error("[xiaosu-workbench] UI error", error);
    } catch (e) {
    }
  }
  render() {
    if (this.state.error) {
      return /* @__PURE__ */ h("div", { className: "xs-app" }, this.props.styleNode, /* @__PURE__ */ h("main", { className: "xs-main", id: "xs-main" }, /* @__PURE__ */ h("div", { className: "xs-perm-banner", role: "alert" }, /* @__PURE__ */ h("div", { className: "xs-perm-banner__icon" }, /* @__PURE__ */ h(Icon, { name: "alert", size: 24 })), /* @__PURE__ */ h("h1", { className: "xs-page-header__title" }, "界面遇到未预期的问题"), /* @__PURE__ */ h("p", { className: "xs-muted" }, "小塑 AI 工作台渲染时发生错误，已尽量保护已填写的数据。可以重试；若持续出现，请刷新页面或联系管理员。"), /* @__PURE__ */ h("div", { className: "xs-row", style: { justifyContent: "center" } }, /* @__PURE__ */ h(
        Button,
        {
          variant: "primary",
          icon: "refresh",
          onClick: () => {
            this.setState({ error: null });
          }
        },
        "重试渲染"
      ), /* @__PURE__ */ h(
        Button,
        {
          onClick: () => {
            try {
              window.location.hash = "#/";
              window.location.reload();
            } catch (e) {
            }
          }
        },
        "回到首页"
      )), /* @__PURE__ */ h("pre", { className: "xs-pre", style: { marginTop: 8, maxWidth: "100%", textAlign: "left" } }, String(this.state.error && this.state.error.message || this.state.error || "")))));
    }
    return this.props.children;
  }
};
function NotificationPanel({ items, loading, error, onRead, onRefresh, onClose }) {
  return /* @__PURE__ */ h("div", { className: "xs-popover", role: "dialog", "aria-label": "通知中心" }, /* @__PURE__ */ h("div", { className: "xs-popover__head" }, /* @__PURE__ */ h("span", { className: "xs-popover__title" }, "通知"), /* @__PURE__ */ h("div", { className: "xs-row xs-row--tight" }, /* @__PURE__ */ h(IconButton, { icon: "refresh", label: "刷新通知", size: 15, onClick: onRefresh }), /* @__PURE__ */ h(IconButton, { icon: "close", label: "关闭通知", size: 15, onClick: onClose }))), loading ? /* @__PURE__ */ h("div", { className: "xs-row xs-small xs-muted", style: { padding: 12 } }, /* @__PURE__ */ h(Spinner, { size: 14 }), " 正在加载通知…") : error ? /* @__PURE__ */ h("div", { style: { padding: 12 } }, /* @__PURE__ */ h(ErrorState, { error, compact: true, onRetry: onRefresh, title: "通知加载失败" })) : !items.length ? /* @__PURE__ */ h("div", { className: "xs-small xs-muted", style: { padding: 16, textAlign: "center" } }, "暂无通知") : /* @__PURE__ */ h("div", { className: "xs-popover__list" }, items.map((n) => {
    const read = !!(n.read_at || n.is_read || n.read);
    return /* @__PURE__ */ h(
      "button",
      {
        key: n.id || `${n.title}-${n.created_at}`,
        type: "button",
        className: cx("xs-notif-item", read ? "" : "xs-notif-item--unread"),
        onClick: () => onRead(n)
      },
      /* @__PURE__ */ h("div", { className: "xs-notif-item__title" }, n.title || n.kind || "通知", " ", read ? null : /* @__PURE__ */ h("span", { className: "xs-tag xs-tag--info" }, "未读")),
      /* @__PURE__ */ h("div", { className: "xs-notif-item__body" }, n.body || n.message || n.content || ""),
      /* @__PURE__ */ h("div", { className: "xs-notif-item__time" }, fmtRelative(n.created_at || n.time))
    );
  })));
}
function HelpModal({ open, onClose, me }) {
  return /* @__PURE__ */ h(
    Modal,
    {
      open,
      title: "帮助与快捷键",
      subtitle: "小塑 AI 工作台 · 使用说明与演示数据声明",
      onClose,
      size: "wide",
      icon: "help",
      footer: /* @__PURE__ */ h(Button, { variant: "primary", onClick: onClose }, "知道了")
    },
    /* @__PURE__ */ h("div", { className: "xs-stack" }, /* @__PURE__ */ h(Notice, { tone: "warning", title: "演示数据声明" }, "当前为演示环境时，首页、客户、需求、方案、知识库与基础资料中的数据均为演示数据，不构成生产配方、报价或合规结论；正式使用须由授权人员复核并完成试模/量产验证。"), /* @__PURE__ */ h("div", { className: "xs-help-grid" }, /* @__PURE__ */ h("section", { "aria-labelledby": "xs-help-kb" }, /* @__PURE__ */ h("h3", { className: "xs-subsection__title", id: "xs-help-kb" }, "键盘快捷键"), /* @__PURE__ */ h("div", { className: "xs-help-list" }, /* @__PURE__ */ h("div", { className: "xs-help-list__row" }, /* @__PURE__ */ h("span", null, "跳到主内容"), /* @__PURE__ */ h("span", { className: "xs-kbd" }, "Tab")), /* @__PURE__ */ h("div", { className: "xs-help-list__row" }, /* @__PURE__ */ h("span", null, "打开全局搜索"), /* @__PURE__ */ h("span", null, /* @__PURE__ */ h("span", { className: "xs-kbd" }, "Ctrl/⌘"), " + ", /* @__PURE__ */ h("span", { className: "xs-kbd" }, "K"))), /* @__PURE__ */ h("div", { className: "xs-help-list__row" }, /* @__PURE__ */ h("span", null, "打开本帮助"), /* @__PURE__ */ h("span", { className: "xs-kbd" }, "?")), /* @__PURE__ */ h("div", { className: "xs-help-list__row" }, /* @__PURE__ */ h("span", null, "关闭弹窗 / 抽屉"), /* @__PURE__ */ h("span", { className: "xs-kbd" }, "Esc")), /* @__PURE__ */ h("div", { className: "xs-help-list__row" }, /* @__PURE__ */ h("span", null, "关闭面板内菜单"), /* @__PURE__ */ h("span", { className: "xs-kbd" }, "Esc")), /* @__PURE__ */ h("div", { className: "xs-help-list__row" }, /* @__PURE__ */ h("span", null, "对话框内移动焦点"), /* @__PURE__ */ h("span", null, /* @__PURE__ */ h("span", { className: "xs-kbd" }, "Tab"), " / ", /* @__PURE__ */ h("span", { className: "xs-kbd" }, "Shift"), "+", /* @__PURE__ */ h("span", { className: "xs-kbd" }, "Tab"))), /* @__PURE__ */ h("div", { className: "xs-help-list__row" }, /* @__PURE__ */ h("span", null, "数据助手发送"), /* @__PURE__ */ h("span", null, /* @__PURE__ */ h("span", { className: "xs-kbd" }, "Ctrl/⌘"), " + ", /* @__PURE__ */ h("span", { className: "xs-kbd" }, "Enter"))))), /* @__PURE__ */ h("section", { "aria-labelledby": "xs-help-flow" }, /* @__PURE__ */ h("h3", { className: "xs-subsection__title", id: "xs-help-flow" }, "需求到方案的主流程"), /* @__PURE__ */ h("ol", { className: "xs-help-list", style: { listStyle: "decimal", paddingLeft: 18, gap: 4 } }, /* @__PURE__ */ h("li", null, "客户管理：新建客户、记录联系人与跟进。"), /* @__PURE__ */ h("li", null, "需求及方案管理：新增需求，上传图片/文件，助手结构化澄清（最多 3 个问题）。"), /* @__PURE__ */ h("li", null, "确认 G0 基线并生成方案（R1 现有产品 / R2 同基体优化 / R3 库外探索需授权）。"), /* @__PURE__ */ h("li", null, "方案详情：查看候选、证据与引用、HTML 报告；G1 方向确认、G2 工程复核封存。"), /* @__PURE__ */ h("li", null, "提交反馈：分批到澄清 / 重匹配 / 优化 / 补证，生成新版本并保留旧版。"))), /* @__PURE__ */ h("section", { "aria-labelledby": "xs-help-role" }, /* @__PURE__ */ h("h3", { className: "xs-subsection__title", id: "xs-help-role" }, "角色与权限说明"), /* @__PURE__ */ h("div", { className: "xs-help-list" }, me && me.role ? /* @__PURE__ */ h("div", { className: "xs-help-list__row" }, /* @__PURE__ */ h("span", null, "当前身份"), /* @__PURE__ */ h("span", { className: "xs-strong" }, me.name, " · ", me.role_label || ROLE_LABELS[me.role] || me.role)) : null, /* @__PURE__ */ h("div", null, "销售：客户与需求录入、跟进、G0、反馈；不能生成方案或执行 G1/G2。"), /* @__PURE__ */ h("div", null, "材料/工艺工程师：需求澄清、G0、生成方案、G1；工艺可执行 G2。"), /* @__PURE__ */ h("div", null, "质量/法规：G2 复核、知识审核、主数据审核、审计查看。"), /* @__PURE__ */ h("div", null, "知识运营管理员：知识审核/发布/退役、主数据、导入。"), /* @__PURE__ */ h("div", null, "只读访客：浏览首页、客户、需求、知识、基础资料；不能写入或审批。"), /* @__PURE__ */ h("div", null, "系统配置仅平台管理员可见；无权限地址会显示无权限说明，不会出现空白页。"), me && me.demo_mode ? /* @__PURE__ */ h("div", null, "演示模式：右上角头像可切换演示用户，用于验收不同角色视图。") : null)), /* @__PURE__ */ h("section", { "aria-labelledby": "xs-help-safe" }, /* @__PURE__ */ h("h3", { className: "xs-subsection__title", id: "xs-help-safe" }, "数据与安全说明"), /* @__PURE__ */ h("div", { className: "xs-help-list" }, /* @__PURE__ */ h("div", null, "方案中的匹配度、可信度、成本区间不是成功率或报价保证；缺口会如实展示。"), /* @__PURE__ */ h("div", null, "报告在受控 iframe 中预览，仅允许弹窗，不开启同源/脚本权限；新窗口打开使用 noopener noreferrer。"), /* @__PURE__ */ h("div", null, "密钥类配置只显示掩码；界面不会回显明文，也不会写入浏览器缓存。"), /* @__PURE__ */ h("div", null, "知识检索在 WeKnora 未配置或不可用时降级为本地证据，并明确提示。"), /* @__PURE__ */ h("div", null, "所有关键写操作写入审计；错误信息附带 trace_id 便于排查。"), /* @__PURE__ */ h("div", null, "导入物性表/配方/工艺时先预检、后提交；运行中任务不会显示为成功。")))), /* @__PURE__ */ h("p", { className: "xs-small xs-muted" }, "使用入口：顶部导航 首页 / 客户管理 / 需求及方案管理 / 知识库管理 / 基础资料 / 系统配置（仅管理员）。更多行为契约见仓库 docs/technical-spec.md 与设计规范。"))
  );
}
function permPage(title, description, ctx) {
  return /* @__PURE__ */ h("div", { className: "xs-perm-banner", role: "alert" }, /* @__PURE__ */ h("div", { className: "xs-perm-banner__icon" }, /* @__PURE__ */ h(Icon, { name: "lock", size: 24 })), /* @__PURE__ */ h("h1", { className: "xs-page-header__title" }, title), /* @__PURE__ */ h("p", { className: "xs-muted" }, description), /* @__PURE__ */ h("div", { className: "xs-row", style: { justifyContent: "center" } }, /* @__PURE__ */ h(Button, { variant: "primary", icon: "home", onClick: () => ctx.navigate("/") }, "返回首页")));
}
function App({ tokenCss: tokenCss2 = "", css = "" }) {
  const route = useHashRoute();
  const [me, setMe] = (0, import_react15.useState)(null);
  const [meLoading, setMeLoading] = (0, import_react15.useState)(true);
  const [meError, setMeError] = (0, import_react15.useState)(null);
  const [demoUsers, setDemoUsers] = (0, import_react15.useState)([]);
  const [toasts, setToasts] = (0, import_react15.useState)([]);
  const [assistantOpen, setAssistantOpen] = (0, import_react15.useState)(false);
  const [assistantSeed, setAssistantSeed] = (0, import_react15.useState)("");
  const [helpOpen, setHelpOpen] = (0, import_react15.useState)(false);
  const [notifOpen, setNotifOpen] = (0, import_react15.useState)(false);
  const [notifs, setNotifs] = (0, import_react15.useState)([]);
  const [notifUnread, setNotifUnread] = (0, import_react15.useState)(0);
  const [notifLoading, setNotifLoading] = (0, import_react15.useState)(false);
  const [notifError, setNotifError] = (0, import_react15.useState)(null);
  const [userMenuOpen, setUserMenuOpen] = (0, import_react15.useState)(false);
  const [searchOpen, setSearchOpen] = (0, import_react15.useState)(false);
  const [searchScope, setSearchScope] = (0, import_react15.useState)("requirements");
  const [searchText, setSearchText] = (0, import_react15.useState)("");
  const [health, setHealth] = (0, import_react15.useState)({ loading: true, ok: true, data: null });
  const [switching, setSwitching] = (0, import_react15.useState)(false);
  const [pageNonce, setPageNonce] = (0, import_react15.useState)(0);
  const toastSeq = (0, import_react15.useRef)(0);
  const timers = (0, import_react15.useRef)({});
  const utilsRef = (0, import_react15.useRef)(null);
  const mainRef = (0, import_react15.useRef)(null);
  const shellRef = (0, import_react15.useRef)(null);
  const focusSearchInput = (0, import_react15.useCallback)(() => {
    const el = document.getElementById("xs-global-search");
    if (el && el.focus) el.focus();
  }, []);
  const dismissToast = (0, import_react15.useCallback)((id) => {
    setToasts((list) => list.filter((t) => t.id !== id));
    if (timers.current[id]) {
      window.clearTimeout(timers.current[id]);
      delete timers.current[id];
    }
  }, []);
  const pushToast = (0, import_react15.useCallback)(
    (kind, message, opts = {}) => {
      const id = ++toastSeq.current;
      const k = kind === "error" ? "error" : kind === "success" ? "success" : kind === "warning" ? "warning" : "info";
      const item = { id, kind: k, message: String(message || ""), detail: opts.detail || errorMeta(opts.error) };
      setToasts((list) => [...list.slice(-2), item]);
      if (k !== "error" && !opts.persistent) {
        const ms = k === "success" ? 3200 : 3800;
        timers.current[id] = window.setTimeout(() => dismissToast(id), ms);
      }
      return id;
    },
    [dismissToast]
  );
  (0, import_react15.useEffect)(() => {
    const t = timers.current;
    return () => {
      Object.keys(t).forEach((k) => window.clearTimeout(t[k]));
    };
  }, []);
  const refreshMe = (0, import_react15.useCallback)(async () => {
    setMeLoading(true);
    setMeError(null);
    try {
      const data = await api.me();
      const normalized = normalizeMe(data || {});
      setMe(normalized);
      try {
        if (normalized.id && !window.localStorage.getItem("xiaosu.user")) setUserId(normalized.id);
      } catch (e) {
      }
      return normalized;
    } catch (e) {
      setMeError(e);
      return null;
    } finally {
      setMeLoading(false);
    }
  }, []);
  const loadDemoUsers = (0, import_react15.useCallback)(async (isDemo) => {
    if (!isDemo) {
      setDemoUsers([]);
      return;
    }
    try {
      const data = await api.demoUsers();
      const arr = listOf(data && data.users ? data.users : data);
      setDemoUsers(
        arr.map((u) => ({
          id: u.id,
          name: u.name || u.id,
          role: u.role || "",
          role_label: u.role_label || ROLE_LABELS[u.role] || u.role || "",
          title: u.title || ""
        }))
      );
    } catch (e) {
      setDemoUsers([]);
    }
  }, []);
  const loadNotifications = (0, import_react15.useCallback)(async () => {
    setNotifLoading(true);
    setNotifError(null);
    try {
      const data = await api.notifications({ page_size: 20 });
      setNotifs(listOf(data));
      const list = listOf(data);
      if (data && typeof data.unread === "number") setNotifUnread(data.unread);
      else setNotifUnread(list.filter((n) => !(n.read_at || n.is_read || n.read)).length);
    } catch (e) {
      setNotifError(e);
    } finally {
      setNotifLoading(false);
    }
  }, []);
  const checkApi = (0, import_react15.useCallback)(async () => {
    setHealth({ loading: true, ok: true, data: null });
    try {
      const res = await api.health();
      setHealth({ loading: false, ok: !!(res && res.ok), data: res && res.data, error: res && res.error });
    } catch (e) {
      setHealth({ loading: false, ok: false, error: e });
    }
  }, []);
  (0, import_react15.useEffect)(() => {
    let alive = true;
    (async () => {
      const [m] = await Promise.all([refreshMe(), checkApi()]);
      if (!alive) return;
      if (m) {
        loadDemoUsers(m.demo_mode);
        loadNotifications();
      }
    })();
    return () => {
      alive = false;
    };
  }, []);
  (0, import_react15.useEffect)(() => {
    if (!notifOpen && !userMenuOpen && !searchOpen) return void 0;
    const onDoc = (e) => {
      if (utilsRef.current && !utilsRef.current.contains(e.target)) {
        setNotifOpen(false);
        setUserMenuOpen(false);
        setSearchOpen(false);
      }
    };
    document.addEventListener("mousedown", onDoc);
    return () => document.removeEventListener("mousedown", onDoc);
  }, [notifOpen, userMenuOpen, searchOpen]);
  (0, import_react15.useEffect)(() => {
    const onKey = (e) => {
      const t = e.target;
      const typing = t && (t.tagName === "INPUT" || t.tagName === "TEXTAREA" || t.tagName === "SELECT" || t.isContentEditable);
      if ((e.ctrlKey || e.metaKey) && String(e.key).toLowerCase() === "k") {
        e.preventDefault();
        setNotifOpen(false);
        setUserMenuOpen(false);
        setSearchOpen(true);
        window.setTimeout(focusSearchInput, 30);
        return;
      }
      if (e.key === "?" && !typing && !e.ctrlKey && !e.metaKey && !e.altKey) {
        e.preventDefault();
        setHelpOpen(true);
        return;
      }
      if (e.key === "Escape") {
        if (notifOpen || userMenuOpen || searchOpen) {
          setNotifOpen(false);
          setUserMenuOpen(false);
          setSearchOpen(false);
        }
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [notifOpen, userMenuOpen, searchOpen, focusSearchInput]);
  const lastPath = (0, import_react15.useRef)(route.path);
  (0, import_react15.useEffect)(() => {
    if (lastPath.current !== route.path) {
      lastPath.current = route.path;
      try {
        const scroller = shellRef.current;
        if (scroller && typeof scroller.scrollTo === "function") {
          scroller.scrollTo({ top: 0, behavior: "auto" });
        } else {
          window.scrollTo({ top: 0, behavior: "auto" });
        }
      } catch (e) {
      }
    }
  }, [route.path]);
  (0, import_react15.useEffect)(() => {
    setNotifOpen(false);
    setUserMenuOpen(false);
    setSearchOpen(false);
  }, [me && me.id]);
  const navigate = (0, import_react15.useCallback)((path, opts) => navigateTo(path, opts), []);
  const can = (0, import_react15.useCallback)(
    (perm) => {
      if (!me) return false;
      return canDo(me, perm);
    },
    [me]
  );
  const switchUser = (0, import_react15.useCallback)(
    async (u) => {
      if (!u || switching) return;
      setSwitching(true);
      setUserMenuOpen(false);
      try {
        try {
          await api.demoSwitch(u.id);
        } catch (e) {
          if (!(e && (e.status === 404 || e.status === 405))) {
            pushToast("error", `切换身份请求失败：${errorText(e)}`, { error: e });
          }
        }
        setUserId(u.id);
        setPageNonce((n) => n + 1);
        setNotifs([]);
        const next = await refreshMe();
        if (next) {
          loadNotifications();
          pushToast("success", `已切换为 ${next.name}（${next.role_label || ROLE_LABELS[next.role] || next.role}）`);
        } else {
          pushToast("warning", "已更新本地身份，但刷新当前用户信息失败，请重试。");
        }
      } catch (e) {
        pushToast("error", `切换身份失败：${errorText(e)}`);
      } finally {
        setSwitching(false);
      }
    },
    [switching, refreshMe, loadNotifications, pushToast]
  );
  const doSearch = () => {
    const q = searchText.trim();
    setSearchOpen(false);
    if (!q) {
      pushToast("info", "请输入搜索关键词");
      return;
    }
    if (searchScope === "customers") navigate(`/customers?search=${encodeURIComponent(q)}`);
    else navigate(`/requirements?q=${encodeURIComponent(q)}`);
  };
  const openAssistant = (0, import_react15.useCallback)((seed) => {
    setAssistantSeed(seed || "");
    setAssistantOpen(true);
    setNotifOpen(false);
    setUserMenuOpen(false);
    setSearchOpen(false);
  }, []);
  const markRead = async (n) => {
    try {
      if (!(n.read_at || n.is_read || n.read)) {
        await api.readNotification(n.id);
        setNotifs((list) => list.map((x) => x.id === n.id ? { ...x, is_read: true, read_at: (/* @__PURE__ */ new Date()).toISOString() } : x));
        setNotifUnread((c) => Math.max(0, Number(c || 0) - 1));
      }
    } catch (e) {
    }
    const target = n.link || n.url || n.href || n.action_url;
    if (target) {
      setNotifOpen(false);
      const t = String(target);
      if (/^https?:\/\//i.test(t)) window.open(t, "_blank", "noopener,noreferrer");
      else navigate(t.startsWith("#") ? t.slice(1) : t.startsWith("/") ? t : `/${t}`);
    }
  };
  const markAllRead = async () => {
    const unread = notifs.filter((n) => !(n.read_at || n.is_read || n.read));
    for (let i = 0; i < unread.length; i += 1) {
      try {
        await api.readNotification(unread[i].id);
      } catch (e) {
      }
    }
    setNotifs((list) => list.map((x) => ({ ...x, is_read: true, read_at: x.read_at || (/* @__PURE__ */ new Date()).toISOString() })));
    setNotifUnread(0);
  };
  const unreadCount = (0, import_react15.useMemo)(() => {
    const c = notifs.filter((n) => !(n.read_at || n.is_read || n.read)).length;
    if (notifUnread) return notifUnread;
    if (notifs.length) return c;
    return Number(me && me.unread) || 0;
  }, [notifs, me, notifUnread]);
  const activeNav = (0, import_react15.useMemo)(() => {
    const first = route.segs[0] || "";
    if (!first) return "home";
    if (first === "customers") return "customers";
    if (first === "requirements") return "requirements";
    if (first === "knowledge") return "knowledge";
    if (first === "master-data") return "masterData";
    if (first === "settings") return "settings";
    return "";
  }, [route.segs]);
  const ctx = (0, import_react15.useMemo)(
    () => ({
      me,
      can,
      users: demoUsers,
      demo: !!(me && me.demo_mode),
      route,
      navigate,
      toast: pushToast,
      reloadMe: refreshMe,
      openAssistant,
      pageNonce,
      isAdmin: !!(me && (me.role === "admin" || me.is_admin))
    }),
    [me, can, demoUsers, route, navigate, pushToast, refreshMe, openAssistant, pageNonce]
  );
  const visibleNav = NAV_ITEMS.filter((n) => !n.adminOnly || me && (me.role === "admin" || me.is_admin));
  let content = null;
  let pageKey = `${pageNonce}:${route.path}`;
  if (meLoading && !me) {
    content = /* @__PURE__ */ h("div", { className: "xs-card" }, /* @__PURE__ */ h(LoadingBlock, { label: "正在加载工作台…", rows: 4 }));
  } else if (!me && meError) {
    content = /* @__PURE__ */ h("div", { className: "xs-stack" }, /* @__PURE__ */ h(
      ErrorState,
      {
        title: "无法加载当前用户",
        error: meError,
        onRetry: () => {
          refreshMe();
          checkApi();
        }
      }
    ), /* @__PURE__ */ h("div", { className: "xs-card" }, /* @__PURE__ */ h("h2", { className: "xs-card__title" }, "接下来可以怎么做"), /* @__PURE__ */ h("p", { className: "xs-muted", style: { marginTop: 6 } }, "若演示数据库被重置，本地保存的身份可能已失效。可以尝试以默认演示管理员身份重新进入工作台，或联系管理员确认服务状态。"), /* @__PURE__ */ h("div", { className: "xs-row", style: { marginTop: 12 } }, /* @__PURE__ */ h(
      Button,
      {
        icon: "user",
        onClick: () => {
          setUserId(DEFAULT_USER2);
          setPageNonce((n) => n + 1);
          refreshMe();
        }
      },
      "使用默认演示管理员（user-admin）"
    ), /* @__PURE__ */ h(Button, { icon: "refresh", onClick: checkApi }, "重新检查服务健康"))));
  } else if (me) {
    const segs = route.segs;
    if (!segs.length) {
      content = /* @__PURE__ */ h(HomePage, { ctx });
    } else if (segs[0] === "customers") {
      if (segs[1] === "new") content = /* @__PURE__ */ h(CustomersPage, { ctx, mode: "new" });
      else if (segs[1]) content = /* @__PURE__ */ h(CustomersPage, { ctx, mode: "detail", id: segs[1] });
      else content = /* @__PURE__ */ h(CustomersPage, { ctx, mode: "list" });
    } else if (segs[0] === "requirements") {
      if (segs[1] && segs[2] === "solutions" && segs[3]) {
        content = /* @__PURE__ */ h(SchemeDetailPage, { ctx, requirementId: segs[1], schemeKey: segs[3] });
      } else if (segs[1]) {
        content = /* @__PURE__ */ h(RequirementDetailPage, { ctx, id: segs[1] });
      } else {
        content = /* @__PURE__ */ h(RequirementsPage, { ctx });
      }
    } else if (segs[0] === "knowledge") {
      content = /* @__PURE__ */ h(KnowledgePage, { ctx });
    } else if (segs[0] === "master-data") {
      content = /* @__PURE__ */ h(MasterDataPage, { ctx });
    } else if (segs[0] === "settings") {
      if (me.role !== "admin" && !me.is_admin) {
        content = permPage("无权限访问系统配置", "系统配置仅对平台管理员开放。当前账号没有查看配置、密钥、用户与调度信息的权限；如需调整请联系管理员，或切换到有权限的演示用户。", ctx);
      } else {
        content = /* @__PURE__ */ h(SettingsPage, { ctx });
      }
    } else {
      content = /* @__PURE__ */ h("div", { className: "xs-perm-banner", role: "alert" }, /* @__PURE__ */ h("div", { className: "xs-perm-banner__icon" }, /* @__PURE__ */ h(Icon, { name: "search", size: 24 })), /* @__PURE__ */ h("h1", { className: "xs-page-header__title" }, "页面不存在"), /* @__PURE__ */ h("p", { className: "xs-muted" }, "没有找到该地址对应的页面。可能链接已失效，或您输入的路径有误。"), /* @__PURE__ */ h("div", { className: "xs-row", style: { justifyContent: "center" } }, /* @__PURE__ */ h(Button, { variant: "primary", icon: "home", onClick: () => navigate("/") }, "返回首页")));
    }
  }
  const demo = !!(me && me.demo_mode);
  const showApiBanner = !health.loading && !health.ok;
  return /* @__PURE__ */ h(AppErrorBoundary, { styleNode: /* @__PURE__ */ h("style", null, tokenCss2 + "\n" + css) }, /* @__PURE__ */ h("div", { className: "xs-app", ref: shellRef }, /* @__PURE__ */ h("style", null, tokenCss2 + "\n" + css), /* @__PURE__ */ h(
    "a",
    {
      className: "xs-skip-link",
      href: "#xs-main",
      onClick: (e) => {
        e.preventDefault();
        if (mainRef.current) mainRef.current.focus();
      }
    },
    "跳到主内容"
  ), showApiBanner ? /* @__PURE__ */ h("div", { className: "xs-api-banner", role: "alert" }, /* @__PURE__ */ h(Icon, { name: "alert", size: 15 }), /* @__PURE__ */ h("span", null, "小塑服务暂时不可用或健康检查失败，页面数据可能无法加载。已加载内容保持可见。"), /* @__PURE__ */ h("button", { type: "button", className: "xs-btn xs-btn--secondary xs-btn--compact", onClick: checkApi }, /* @__PURE__ */ h(Icon, { name: "refresh", size: 14 }), " 重新检查")) : null, /* @__PURE__ */ h("header", { className: "xs-topbar" }, /* @__PURE__ */ h("div", { className: "xs-topbar__inner" }, /* @__PURE__ */ h("a", { className: "xs-brand", href: "#/", "aria-label": "小塑 AI 工作台首页" }, /* @__PURE__ */ h(Icon, { size: 28 }), /* @__PURE__ */ h("span", { className: "xs-brand__name" }, "小塑 AI"), /* @__PURE__ */ h("span", { className: "xs-brand__tag" }, "工作台")), /* @__PURE__ */ h("nav", { className: "xs-nav", "aria-label": "主导航" }, visibleNav.map((n) => /* @__PURE__ */ h(
    "a",
    {
      key: n.id,
      className: "xs-nav__item",
      href: `#${n.path}`,
      "aria-current": activeNav === n.id ? "page" : void 0,
      onClick: (e) => {
        e.preventDefault();
        navigate(n.path);
      }
    },
    n.label
  ))), /* @__PURE__ */ h("div", { className: "xs-topbar__utils", ref: utilsRef }, demo ? /* @__PURE__ */ h("span", { className: "xs-demo-pill", title: "当前展示演示数据，不构成生产配方/报价/合规结论" }, /* @__PURE__ */ h(Icon, { name: "sparkle", size: 13 }), "演示数据 · 非生产配方") : null, /* @__PURE__ */ h(
    IconButton,
    {
      icon: "search",
      label: "全局搜索（Ctrl+K）",
      "aria-haspopup": "dialog",
      "aria-expanded": searchOpen ? "true" : "false",
      onClick: () => {
        setUserMenuOpen(false);
        setNotifOpen(false);
        setSearchOpen((v) => !v);
        window.setTimeout(focusSearchInput, 40);
      }
    }
  ), /* @__PURE__ */ h(
    IconButton,
    {
      icon: "bot",
      label: "打开数据助手",
      onClick: () => openAssistant("")
    }
  ), /* @__PURE__ */ h("span", { style: { position: "relative" } }, /* @__PURE__ */ h(
    IconButton,
    {
      icon: "bell",
      label: unreadCount ? `通知，${unreadCount} 条未读` : "通知",
      "aria-haspopup": "dialog",
      "aria-expanded": notifOpen ? "true" : "false",
      onClick: () => {
        setUserMenuOpen(false);
        setSearchOpen(false);
        if (!notifOpen) loadNotifications();
        setNotifOpen((v) => !v);
      }
    }
  ), unreadCount > 0 ? /* @__PURE__ */ h("span", { className: "xs-icon-btn__dot", "aria-hidden": "true" }, unreadCount > 99 ? "99+" : unreadCount) : null), /* @__PURE__ */ h(IconButton, { icon: "help", label: "帮助与快捷键", onClick: () => setHelpOpen(true) }), /* @__PURE__ */ h(
    "button",
    {
      type: "button",
      className: "xs-user-btn",
      "aria-haspopup": "menu",
      "aria-expanded": userMenuOpen ? "true" : "false",
      "aria-label": `当前用户 ${me ? me.name : ""}，打开用户菜单`,
      onClick: () => {
        setNotifOpen(false);
        setSearchOpen(false);
        setUserMenuOpen((v) => !v);
      }
    },
    /* @__PURE__ */ h(Avatar, { name: me ? me.name : "?", size: 30 }),
    /* @__PURE__ */ h("span", { className: "xs-user-btn__name" }, me ? me.name : "…"),
    /* @__PURE__ */ h(Icon, { name: "chevronDown", size: 14 })
  ), searchOpen ? /* @__PURE__ */ h("div", { className: "xs-popover", role: "dialog", "aria-label": "全局搜索", style: { width: 320 } }, /* @__PURE__ */ h("div", { className: "xs-popover__head" }, /* @__PURE__ */ h("span", { className: "xs-popover__title" }, "全局搜索"), /* @__PURE__ */ h(IconButton, { icon: "close", label: "关闭搜索", size: 15, onClick: () => setSearchOpen(false) })), /* @__PURE__ */ h("div", { style: { padding: "0 8px 8px" } }, /* @__PURE__ */ h("label", { className: "xs-sr-only", htmlFor: "xs-global-search" }, "搜索关键词"), /* @__PURE__ */ h("div", { className: "xs-row xs-row--nowrap" }, /* @__PURE__ */ h(
    Select,
    {
      "aria-label": "搜索范围",
      value: searchScope,
      onChange: (e) => setSearchScope(e.target.value),
      style: { width: 112, flex: "0 0 auto" }
    },
    /* @__PURE__ */ h("option", { value: "requirements" }, "需求"),
    /* @__PURE__ */ h("option", { value: "customers" }, "客户")
  ), /* @__PURE__ */ h(
    Input,
    {
      id: "xs-global-search",
      placeholder: searchScope === "customers" ? "客户名称 / 联系人 / 电话" : "需求标题 / 描述关键词",
      value: searchText,
      onChange: (e) => setSearchText(e.target.value),
      onKeyDown: (e) => {
        if (e.key === "Enter") {
          e.preventDefault();
          doSearch();
        }
      }
    }
  ), /* @__PURE__ */ h(Button, { variant: "primary", icon: "search", onClick: doSearch }, "搜索")), /* @__PURE__ */ h("p", { className: "xs-small xs-muted", style: { marginTop: 8 } }, "回车跳转到对应列表并带上关键词筛选；搜索只返回当前账号权限范围内的记录。"))) : null, notifOpen ? /* @__PURE__ */ h(
    NotificationPanel,
    {
      items: notifs,
      loading: notifLoading,
      error: notifError,
      onRead: markRead,
      onRefresh: loadNotifications,
      onClose: () => setNotifOpen(false)
    }
  ) : null, userMenuOpen ? /* @__PURE__ */ h("div", { className: "xs-popover", role: "menu", "aria-label": "用户菜单", style: { width: 300 } }, /* @__PURE__ */ h("div", { className: "xs-popover__head" }, /* @__PURE__ */ h("div", null, /* @__PURE__ */ h("div", { className: "xs-popover__title" }, me ? me.name : ""), /* @__PURE__ */ h("div", { className: "xs-small xs-muted" }, me ? `${me.role_label || ROLE_LABELS[me.role] || me.role}${me.email ? ` · ${me.email}` : ""}` : ""), me && (me.tenant_name || me.tenant) ? /* @__PURE__ */ h("div", { className: "xs-small xs-tertiary" }, "租户：", me.tenant_name || me.tenant) : null), /* @__PURE__ */ h(IconButton, { icon: "close", label: "关闭用户菜单", size: 15, onClick: () => setUserMenuOpen(false) })), demo ? /* @__PURE__ */ h("div", null, /* @__PURE__ */ h("div", { className: "xs-small xs-muted", style: { padding: "4px 12px 6px" } }, "演示模式 · 切换身份仅用于验收"), /* @__PURE__ */ h("div", { className: "xs-popover__list", role: "group", "aria-label": "演示用户" }, demoUsers.map((u) => {
    const current = me && u.id === me.id;
    return /* @__PURE__ */ h(
      "button",
      {
        key: u.id,
        type: "button",
        role: "menuitemradio",
        "aria-checked": current ? "true" : "false",
        className: "xs-popover__item",
        disabled: switching,
        onClick: () => switchUser(u)
      },
      /* @__PURE__ */ h(Avatar, { name: u.name, size: 28 }),
      /* @__PURE__ */ h("span", { className: "xs-grow" }, /* @__PURE__ */ h("span", { className: "xs-strong" }, u.name), current ? /* @__PURE__ */ h("span", { className: "xs-tag xs-tag--accent", style: { marginLeft: 6 } }, "当前") : null, /* @__PURE__ */ h("span", { className: "xs-popover__meta" }, u.role_label || ROLE_LABELS[u.role] || u.role, u.title ? ` · ${u.title}` : "")),
      current ? /* @__PURE__ */ h(Icon, { name: "check", size: 16 }) : null
    );
  }), !demoUsers.length ? /* @__PURE__ */ h("div", { className: "xs-small xs-muted", style: { padding: 12 } }, "暂无可切换的演示用户") : null)) : /* @__PURE__ */ h("div", { className: "xs-small xs-muted", style: { padding: "4px 12px 8px" } }, "身份由企业登录 / 受信网关提供，当前环境不支持切换用户。"), /* @__PURE__ */ h("div", { className: "xs-popover__foot" }, /* @__PURE__ */ h(
    "button",
    {
      type: "button",
      className: "xs-popover__item",
      role: "menuitem",
      onClick: () => {
        setUserMenuOpen(false);
        setHelpOpen(true);
      }
    },
    /* @__PURE__ */ h(Icon, { name: "help", size: 16 }),
    " 帮助与快捷键"
  ), /* @__PURE__ */ h(
    "button",
    {
      type: "button",
      className: "xs-popover__item",
      role: "menuitem",
      onClick: () => {
        setUserMenuOpen(false);
        refreshMe();
        loadNotifications();
        setPageNonce((n) => n + 1);
        pushToast("info", "已刷新当前用户与页面数据");
      }
    },
    /* @__PURE__ */ h(Icon, { name: "refresh", size: 16 }),
    " 刷新当前用户与数据"
  ))) : null))), /* @__PURE__ */ h("main", { id: "xs-main", className: "xs-main", ref: mainRef, tabIndex: -1 }, /* @__PURE__ */ h(Fragment, { key: pageKey }, content)), /* @__PURE__ */ h("footer", { className: "xs-footer" }, /* @__PURE__ */ h("div", { className: "xs-footer__inner" }, /* @__PURE__ */ h("span", null, demo ? "演示数据，不构成生产配方/报价/合规结论；仅供产品演示与工程评审。" : "方案与报告仅供工程评审，不替代试模、量产与合规验证。"), /* @__PURE__ */ h("span", null, "小塑 AI 工作台 · ", fmtDateTime(/* @__PURE__ */ new Date()), me && me.tenant_name ? ` · ${me.tenant_name}` : ""))), /* @__PURE__ */ h(
    Drawer,
    {
      open: assistantOpen,
      title: "数据助手",
      subtitle: "只读查询 · 按当前账号权限与租户范围返回口径、表格与链接",
      size: "md",
      icon: "bot",
      onClose: () => setAssistantOpen(false)
    },
    /* @__PURE__ */ h(AssistantPanel, { ctx, seed: assistantSeed, autoFocus: true, heading: "问一个数据问题", onClose: () => setAssistantOpen(false) })
  ), /* @__PURE__ */ h(HelpModal, { open: helpOpen, onClose: () => setHelpOpen(false), me }), /* @__PURE__ */ h(Toaster, { toasts, onDismiss: dismissToast })));
}

// plugins/xiaosu-workbench/client/src/generated-tokens.js
var tokenCss = ':root{\n  --xs-color-brand: #141414;\n  --xs-color-brand-hover: #000000;\n  --xs-color-brand-soft: #F5F5F5;\n  --xs-color-bg-subtle: #F5F5F5;\n  --xs-color-bg-page: #FFFFFF;\n  --xs-color-bg-pressed: #ECECEC;\n  --xs-color-accent: #00B24C;\n  --xs-color-accent-text: #00753A;\n  --xs-color-accent-soft: #E9F8EF;\n  --xs-color-cobalt: #0076FD;\n  --xs-color-cobalt-soft: #EAF4FF;\n  --xs-color-text-primary: #141414;\n  --xs-color-text-secondary: #595959;\n  --xs-color-text-tertiary: #737373;\n  --xs-color-text-inverse: #FFFFFF;\n  --xs-color-border: #8A8A8A;\n  --xs-color-border-subtle: #E8E8E8;\n  --xs-color-success: #137A46;\n  --xs-color-success-soft: #E9F8EF;\n  --xs-color-warning: #A35A00;\n  --xs-color-warning-soft: #FFF4E5;\n  --xs-color-danger: #C7362F;\n  --xs-color-danger-soft: #FCEDEC;\n  --xs-color-danger-hover: #B22F29;\n  --xs-color-danger-active: #9B2823;\n  --xs-color-info: #0066CC;\n  --xs-color-info-soft: #EAF4FF;\n  --xs-color-overlay: rgba(20, 20, 20, 0.48);\n  --xs-color-link: var(--xs-color-info);\n  --xs-color-link-hover: var(--xs-color-info);\n  --xs-color-link-hover-decoration: var(--xs-color-cobalt);\n  --xs-chart-series-one: var(--xs-color-cobalt);\n  --xs-chart-series-two: var(--xs-color-accent);\n  --xs-chart-series-three: var(--xs-color-border);\n  --xs-chart-grid: var(--xs-color-border-subtle);\n  --xs-chart-axis: var(--xs-color-border);\n  --xs-chart-label: var(--xs-color-text-secondary);\n  --xs-chart-max-series: 6;\n  --xs-typography-family-sans: "Inter", "PingFang SC", "Microsoft YaHei", "Noto Sans SC", "Segoe UI", sans-serif;\n  --xs-typography-family-mono: "JetBrains Mono", "Cascadia Code", Consolas, monospace;\n  --xs-typography-weight-regular: 400;\n  --xs-typography-weight-medium: 500;\n  --xs-typography-weight-semibold: 600;\n  --xs-typography-weight-bold: 700;\n  --xs-typography-letter-spacing-normal: 0;\n  --xs-typography-letter-spacing-tight: -0.02em;\n  --xs-typography-letter-spacing-eyebrow: 0.08em;\n  --xs-typography-scale-eyebrow-font-size: 11px;\n  --xs-typography-scale-eyebrow-line-height: 16px;\n  --xs-typography-scale-eyebrow-font-weight: 600;\n  --xs-typography-scale-eyebrow-font-family: var(--xs-typography-family-mono);\n  --xs-typography-scale-eyebrow-letter-spacing: 0.08em;\n  --xs-typography-scale-eyebrow-text-transform: uppercase;\n  --xs-typography-scale-caption-font-size: 12px;\n  --xs-typography-scale-caption-line-height: 18px;\n  --xs-typography-scale-caption-font-weight: 400;\n  --xs-typography-scale-kpi-label-font-size: 12px;\n  --xs-typography-scale-kpi-label-line-height: 18px;\n  --xs-typography-scale-kpi-label-font-weight: 500;\n  --xs-typography-scale-badge-font-size: 12px;\n  --xs-typography-scale-badge-line-height: 18px;\n  --xs-typography-scale-badge-font-weight: 500;\n  --xs-typography-scale-version-font-size: 12px;\n  --xs-typography-scale-version-line-height: 18px;\n  --xs-typography-scale-version-font-weight: 500;\n  --xs-typography-scale-version-font-family: var(--xs-typography-family-mono);\n  --xs-typography-scale-version-font-variant-numeric: tabular-nums;\n  --xs-typography-scale-label-font-size: 14px;\n  --xs-typography-scale-label-line-height: 20px;\n  --xs-typography-scale-label-font-weight: 500;\n  --xs-typography-scale-body-font-size: 14px;\n  --xs-typography-scale-body-line-height: 22px;\n  --xs-typography-scale-body-font-weight: 400;\n  --xs-typography-scale-button-font-size: 14px;\n  --xs-typography-scale-button-line-height: 20px;\n  --xs-typography-scale-button-font-weight: 600;\n  --xs-typography-scale-nav-item-font-size: 14px;\n  --xs-typography-scale-nav-item-line-height: 20px;\n  --xs-typography-scale-nav-item-font-weight: 500;\n  --xs-typography-scale-nav-item-active-font-size: 14px;\n  --xs-typography-scale-nav-item-active-line-height: 20px;\n  --xs-typography-scale-nav-item-active-font-weight: 700;\n  --xs-typography-scale-table-header-font-size: 13px;\n  --xs-typography-scale-table-header-line-height: 20px;\n  --xs-typography-scale-table-header-font-weight: 600;\n  --xs-typography-scale-report-body-font-size: 16px;\n  --xs-typography-scale-report-body-line-height: 28px;\n  --xs-typography-scale-report-body-font-weight: 400;\n  --xs-typography-scale-card-title-font-size: 16px;\n  --xs-typography-scale-card-title-line-height: 24px;\n  --xs-typography-scale-card-title-font-weight: 600;\n  --xs-typography-scale-section-title-font-size: 18px;\n  --xs-typography-scale-section-title-line-height: 26px;\n  --xs-typography-scale-section-title-font-weight: 700;\n  --xs-typography-scale-drawer-title-font-size: 18px;\n  --xs-typography-scale-drawer-title-line-height: 26px;\n  --xs-typography-scale-drawer-title-font-weight: 700;\n  --xs-typography-scale-dialog-title-font-size: 20px;\n  --xs-typography-scale-dialog-title-line-height: 28px;\n  --xs-typography-scale-dialog-title-font-weight: 700;\n  --xs-typography-scale-h1-font-size: 24px;\n  --xs-typography-scale-h1-line-height: 32px;\n  --xs-typography-scale-h1-font-weight: 700;\n  --xs-typography-scale-kpi-value-font-size: 32px;\n  --xs-typography-scale-kpi-value-line-height: 40px;\n  --xs-typography-scale-kpi-value-font-weight: 700;\n  --xs-typography-scale-kpi-value-font-family: var(--xs-typography-family-mono);\n  --xs-typography-scale-kpi-value-font-variant-numeric: tabular-nums;\n  --xs-typography-scale-display-font-size: 32px;\n  --xs-typography-scale-display-line-height: 40px;\n  --xs-typography-scale-display-font-weight: 700;\n  --xs-typography-scale-display-large-font-size: 40px;\n  --xs-typography-scale-display-large-line-height: 48px;\n  --xs-typography-scale-display-large-font-weight: 700;\n  --xs-spacing-base: 4px;\n  --xs-spacing-4: 4px;\n  --xs-spacing-8: 8px;\n  --xs-spacing-12: 12px;\n  --xs-spacing-16: 16px;\n  --xs-spacing-20: 20px;\n  --xs-spacing-24: 24px;\n  --xs-spacing-32: 32px;\n  --xs-spacing-40: 40px;\n  --xs-spacing-48: 48px;\n  --xs-spacing-64: 64px;\n  --xs-radius-sm: 4px;\n  --xs-radius-md: 8px;\n  --xs-radius-lg: 12px;\n  --xs-radius-xl: 16px;\n  --xs-radius-pill: 999px;\n  --xs-shadow-card: 0 1px 2px rgba(20, 20, 20, 0.04), 0 1px 3px rgba(20, 20, 20, 0.06);\n  --xs-shadow-raised: 0 8px 24px rgba(20, 20, 20, 0.12);\n  --xs-layout-top-nav-height: 64px;\n  --xs-layout-page-header-height: 56px;\n  --xs-layout-page-header-max-height: 160px;\n  --xs-layout-content-max-width: 1440px;\n  --xs-layout-content-center-min-width: 1600px;\n  --xs-layout-report-max-width: 960px;\n  --xs-layout-report-evidence-width: 320px;\n  --xs-layout-assistant-width: 360px;\n  --xs-layout-drawer-width-min: 360px;\n  --xs-layout-drawer-width-default: 360px;\n  --xs-layout-drawer-width-max: 520px;\n  --xs-layout-dialog-width-confirm: 480px;\n  --xs-layout-dialog-width-wide-min: 720px;\n  --xs-layout-dialog-width-wide: 840px;\n  --xs-layout-dialog-width-wide-max: 960px;\n  --xs-layout-grid-columns: 12;\n  --xs-layout-grid-gutter: 24px;\n  --xs-layout-page-safe-x: 32px;\n  --xs-layout-page-safe-narrow: 16px;\n  --xs-layout-section-gap-min: 24px;\n  --xs-layout-section-gap-max: 32px;\n  --xs-breakpoints-xs: 390px;\n  --xs-breakpoints-sm: 768px;\n  --xs-breakpoints-md: 960px;\n  --xs-breakpoints-lg: 1280px;\n  --xs-breakpoints-xl: 1600px;\n  --xs-z-index-base: 0;\n  --xs-z-index-sticky: 10;\n  --xs-z-index-nav: 100;\n  --xs-z-index-drawer: 200;\n  --xs-z-index-dialog: 300;\n  --xs-z-index-toast: 400;\n  --xs-z-index-skip-link: 500;\n  --xs-focus-ring-width: 2px;\n  --xs-focus-ring-offset: 2px;\n  --xs-focus-ring-color: var(--xs-color-cobalt);\n  --xs-focus-ring-style: solid;\n  --xs-motion-duration-fast: 120ms;\n  --xs-motion-duration-base: 160ms;\n  --xs-motion-duration-slow: 200ms;\n  --xs-motion-duration-drawer: 240ms;\n  --xs-motion-easing: cubic-bezier(0, 0, 0.2, 1);\n  --xs-motion-reduced-motion-duration: 0.01ms;\n  --xs-touch-target-min: 44px;\n  --xs-touch-target-button-height: 36px;\n  --xs-touch-target-button-height-compact: 32px;\n  --xs-touch-target-icon-button-height: 36px;\n  --xs-touch-target-input-height-min: 36px;\n  --xs-touch-target-input-height-max: 40px;\n  --xs-icon-size-sm: 16px;\n  --xs-icon-size-md: 20px;\n  --xs-icon-size-lg: 24px;\n  --xs-icon-stroke-width: 1.5;\n  --color-brand: var(--xs-color-brand);\n  --color-brand-hover: var(--xs-color-brand-hover);\n  --color-brand-soft: var(--xs-color-brand-soft);\n  --color-bg-subtle: var(--xs-color-bg-subtle);\n  --color-bg-page: var(--xs-color-bg-page);\n  --color-bg-pressed: var(--xs-color-bg-pressed);\n  --color-accent: var(--xs-color-accent);\n  --color-accent-text: var(--xs-color-accent-text);\n  --color-accent-soft: var(--xs-color-accent-soft);\n  --color-cobalt: var(--xs-color-cobalt);\n  --color-cobalt-soft: var(--xs-color-cobalt-soft);\n  --color-text-primary: var(--xs-color-text-primary);\n  --color-text-secondary: var(--xs-color-text-secondary);\n  --color-text-tertiary: var(--xs-color-text-tertiary);\n  --color-text-inverse: var(--xs-color-text-inverse);\n  --color-border: var(--xs-color-border);\n  --color-border-subtle: var(--xs-color-border-subtle);\n  --color-success: var(--xs-color-success);\n  --color-success-soft: var(--xs-color-success-soft);\n  --color-warning: var(--xs-color-warning);\n  --color-warning-soft: var(--xs-color-warning-soft);\n  --color-danger: var(--xs-color-danger);\n  --color-danger-soft: var(--xs-color-danger-soft);\n  --color-danger-hover: var(--xs-color-danger-hover);\n  --color-danger-active: var(--xs-color-danger-active);\n  --color-info: var(--xs-color-info);\n  --color-info-soft: var(--xs-color-info-soft);\n  --color-overlay: var(--xs-color-overlay);\n  --color-link: var(--xs-color-link);\n  --color-link-hover: var(--xs-color-link-hover);\n  --color-link-hover-decoration: var(--xs-color-link-hover-decoration);\n  --chart-series-one: var(--xs-chart-series-one);\n  --chart-series-two: var(--xs-chart-series-two);\n  --chart-series-three: var(--xs-chart-series-three);\n  --chart-grid: var(--xs-chart-grid);\n  --chart-axis: var(--xs-chart-axis);\n  --chart-label: var(--xs-chart-label);\n  --chart-max-series: var(--xs-chart-max-series);\n  --typography-family-sans: var(--xs-typography-family-sans);\n  --typography-family-mono: var(--xs-typography-family-mono);\n  --typography-weight-regular: var(--xs-typography-weight-regular);\n  --typography-weight-medium: var(--xs-typography-weight-medium);\n  --typography-weight-semibold: var(--xs-typography-weight-semibold);\n  --typography-weight-bold: var(--xs-typography-weight-bold);\n  --typography-letter-spacing-normal: var(--xs-typography-letter-spacing-normal);\n  --typography-letter-spacing-tight: var(--xs-typography-letter-spacing-tight);\n  --typography-letter-spacing-eyebrow: var(--xs-typography-letter-spacing-eyebrow);\n  --typography-scale-eyebrow-font-size: var(--xs-typography-scale-eyebrow-font-size);\n  --typography-scale-eyebrow-line-height: var(--xs-typography-scale-eyebrow-line-height);\n  --typography-scale-eyebrow-font-weight: var(--xs-typography-scale-eyebrow-font-weight);\n  --typography-scale-eyebrow-font-family: var(--xs-typography-scale-eyebrow-font-family);\n  --typography-scale-eyebrow-letter-spacing: var(--xs-typography-scale-eyebrow-letter-spacing);\n  --typography-scale-eyebrow-text-transform: var(--xs-typography-scale-eyebrow-text-transform);\n  --typography-scale-caption-font-size: var(--xs-typography-scale-caption-font-size);\n  --typography-scale-caption-line-height: var(--xs-typography-scale-caption-line-height);\n  --typography-scale-caption-font-weight: var(--xs-typography-scale-caption-font-weight);\n  --typography-scale-kpi-label-font-size: var(--xs-typography-scale-kpi-label-font-size);\n  --typography-scale-kpi-label-line-height: var(--xs-typography-scale-kpi-label-line-height);\n  --typography-scale-kpi-label-font-weight: var(--xs-typography-scale-kpi-label-font-weight);\n  --typography-scale-badge-font-size: var(--xs-typography-scale-badge-font-size);\n  --typography-scale-badge-line-height: var(--xs-typography-scale-badge-line-height);\n  --typography-scale-badge-font-weight: var(--xs-typography-scale-badge-font-weight);\n  --typography-scale-version-font-size: var(--xs-typography-scale-version-font-size);\n  --typography-scale-version-line-height: var(--xs-typography-scale-version-line-height);\n  --typography-scale-version-font-weight: var(--xs-typography-scale-version-font-weight);\n  --typography-scale-version-font-family: var(--xs-typography-scale-version-font-family);\n  --typography-scale-version-font-variant-numeric: var(--xs-typography-scale-version-font-variant-numeric);\n  --typography-scale-label-font-size: var(--xs-typography-scale-label-font-size);\n  --typography-scale-label-line-height: var(--xs-typography-scale-label-line-height);\n  --typography-scale-label-font-weight: var(--xs-typography-scale-label-font-weight);\n  --typography-scale-body-font-size: var(--xs-typography-scale-body-font-size);\n  --typography-scale-body-line-height: var(--xs-typography-scale-body-line-height);\n  --typography-scale-body-font-weight: var(--xs-typography-scale-body-font-weight);\n  --typography-scale-button-font-size: var(--xs-typography-scale-button-font-size);\n  --typography-scale-button-line-height: var(--xs-typography-scale-button-line-height);\n  --typography-scale-button-font-weight: var(--xs-typography-scale-button-font-weight);\n  --typography-scale-nav-item-font-size: var(--xs-typography-scale-nav-item-font-size);\n  --typography-scale-nav-item-line-height: var(--xs-typography-scale-nav-item-line-height);\n  --typography-scale-nav-item-font-weight: var(--xs-typography-scale-nav-item-font-weight);\n  --typography-scale-nav-item-active-font-size: var(--xs-typography-scale-nav-item-active-font-size);\n  --typography-scale-nav-item-active-line-height: var(--xs-typography-scale-nav-item-active-line-height);\n  --typography-scale-nav-item-active-font-weight: var(--xs-typography-scale-nav-item-active-font-weight);\n  --typography-scale-table-header-font-size: var(--xs-typography-scale-table-header-font-size);\n  --typography-scale-table-header-line-height: var(--xs-typography-scale-table-header-line-height);\n  --typography-scale-table-header-font-weight: var(--xs-typography-scale-table-header-font-weight);\n  --typography-scale-report-body-font-size: var(--xs-typography-scale-report-body-font-size);\n  --typography-scale-report-body-line-height: var(--xs-typography-scale-report-body-line-height);\n  --typography-scale-report-body-font-weight: var(--xs-typography-scale-report-body-font-weight);\n  --typography-scale-card-title-font-size: var(--xs-typography-scale-card-title-font-size);\n  --typography-scale-card-title-line-height: var(--xs-typography-scale-card-title-line-height);\n  --typography-scale-card-title-font-weight: var(--xs-typography-scale-card-title-font-weight);\n  --typography-scale-section-title-font-size: var(--xs-typography-scale-section-title-font-size);\n  --typography-scale-section-title-line-height: var(--xs-typography-scale-section-title-line-height);\n  --typography-scale-section-title-font-weight: var(--xs-typography-scale-section-title-font-weight);\n  --typography-scale-drawer-title-font-size: var(--xs-typography-scale-drawer-title-font-size);\n  --typography-scale-drawer-title-line-height: var(--xs-typography-scale-drawer-title-line-height);\n  --typography-scale-drawer-title-font-weight: var(--xs-typography-scale-drawer-title-font-weight);\n  --typography-scale-dialog-title-font-size: var(--xs-typography-scale-dialog-title-font-size);\n  --typography-scale-dialog-title-line-height: var(--xs-typography-scale-dialog-title-line-height);\n  --typography-scale-dialog-title-font-weight: var(--xs-typography-scale-dialog-title-font-weight);\n  --typography-scale-h1-font-size: var(--xs-typography-scale-h1-font-size);\n  --typography-scale-h1-line-height: var(--xs-typography-scale-h1-line-height);\n  --typography-scale-h1-font-weight: var(--xs-typography-scale-h1-font-weight);\n  --typography-scale-kpi-value-font-size: var(--xs-typography-scale-kpi-value-font-size);\n  --typography-scale-kpi-value-line-height: var(--xs-typography-scale-kpi-value-line-height);\n  --typography-scale-kpi-value-font-weight: var(--xs-typography-scale-kpi-value-font-weight);\n  --typography-scale-kpi-value-font-family: var(--xs-typography-scale-kpi-value-font-family);\n  --typography-scale-kpi-value-font-variant-numeric: var(--xs-typography-scale-kpi-value-font-variant-numeric);\n  --typography-scale-display-font-size: var(--xs-typography-scale-display-font-size);\n  --typography-scale-display-line-height: var(--xs-typography-scale-display-line-height);\n  --typography-scale-display-font-weight: var(--xs-typography-scale-display-font-weight);\n  --typography-scale-display-large-font-size: var(--xs-typography-scale-display-large-font-size);\n  --typography-scale-display-large-line-height: var(--xs-typography-scale-display-large-line-height);\n  --typography-scale-display-large-font-weight: var(--xs-typography-scale-display-large-font-weight);\n  --spacing-base: var(--xs-spacing-base);\n  --spacing-4: var(--xs-spacing-4);\n  --spacing-8: var(--xs-spacing-8);\n  --spacing-12: var(--xs-spacing-12);\n  --spacing-16: var(--xs-spacing-16);\n  --spacing-20: var(--xs-spacing-20);\n  --spacing-24: var(--xs-spacing-24);\n  --spacing-32: var(--xs-spacing-32);\n  --spacing-40: var(--xs-spacing-40);\n  --spacing-48: var(--xs-spacing-48);\n  --spacing-64: var(--xs-spacing-64);\n  --radius-sm: var(--xs-radius-sm);\n  --radius-md: var(--xs-radius-md);\n  --radius-lg: var(--xs-radius-lg);\n  --radius-xl: var(--xs-radius-xl);\n  --radius-pill: var(--xs-radius-pill);\n  --shadow-card: var(--xs-shadow-card);\n  --shadow-raised: var(--xs-shadow-raised);\n  --layout-top-nav-height: var(--xs-layout-top-nav-height);\n  --layout-page-header-height: var(--xs-layout-page-header-height);\n  --layout-page-header-max-height: var(--xs-layout-page-header-max-height);\n  --layout-content-max-width: var(--xs-layout-content-max-width);\n  --layout-content-center-min-width: var(--xs-layout-content-center-min-width);\n  --layout-report-max-width: var(--xs-layout-report-max-width);\n  --layout-report-evidence-width: var(--xs-layout-report-evidence-width);\n  --layout-assistant-width: var(--xs-layout-assistant-width);\n  --layout-drawer-width-min: var(--xs-layout-drawer-width-min);\n  --layout-drawer-width-default: var(--xs-layout-drawer-width-default);\n  --layout-drawer-width-max: var(--xs-layout-drawer-width-max);\n  --layout-dialog-width-confirm: var(--xs-layout-dialog-width-confirm);\n  --layout-dialog-width-wide-min: var(--xs-layout-dialog-width-wide-min);\n  --layout-dialog-width-wide: var(--xs-layout-dialog-width-wide);\n  --layout-dialog-width-wide-max: var(--xs-layout-dialog-width-wide-max);\n  --layout-grid-columns: var(--xs-layout-grid-columns);\n  --layout-grid-gutter: var(--xs-layout-grid-gutter);\n  --layout-page-safe-x: var(--xs-layout-page-safe-x);\n  --layout-page-safe-narrow: var(--xs-layout-page-safe-narrow);\n  --layout-section-gap-min: var(--xs-layout-section-gap-min);\n  --layout-section-gap-max: var(--xs-layout-section-gap-max);\n  --breakpoints-xs: var(--xs-breakpoints-xs);\n  --breakpoints-sm: var(--xs-breakpoints-sm);\n  --breakpoints-md: var(--xs-breakpoints-md);\n  --breakpoints-lg: var(--xs-breakpoints-lg);\n  --breakpoints-xl: var(--xs-breakpoints-xl);\n  --z-index-base: var(--xs-z-index-base);\n  --z-index-sticky: var(--xs-z-index-sticky);\n  --z-index-nav: var(--xs-z-index-nav);\n  --z-index-drawer: var(--xs-z-index-drawer);\n  --z-index-dialog: var(--xs-z-index-dialog);\n  --z-index-toast: var(--xs-z-index-toast);\n  --z-index-skip-link: var(--xs-z-index-skip-link);\n  --focus-ring-width: var(--xs-focus-ring-width);\n  --focus-ring-offset: var(--xs-focus-ring-offset);\n  --focus-ring-color: var(--xs-focus-ring-color);\n  --focus-ring-style: var(--xs-focus-ring-style);\n  --motion-duration-fast: var(--xs-motion-duration-fast);\n  --motion-duration-base: var(--xs-motion-duration-base);\n  --motion-duration-slow: var(--xs-motion-duration-slow);\n  --motion-duration-drawer: var(--xs-motion-duration-drawer);\n  --motion-easing: var(--xs-motion-easing);\n  --motion-reduced-motion-duration: var(--xs-motion-reduced-motion-duration);\n  --touch-target-min: var(--xs-touch-target-min);\n  --touch-target-button-height: var(--xs-touch-target-button-height);\n  --touch-target-button-height-compact: var(--xs-touch-target-button-height-compact);\n  --touch-target-icon-button-height: var(--xs-touch-target-icon-button-height);\n  --touch-target-input-height-min: var(--xs-touch-target-input-height-min);\n  --touch-target-input-height-max: var(--xs-touch-target-input-height-max);\n  --icon-size-sm: var(--xs-icon-size-sm);\n  --icon-size-md: var(--xs-icon-size-md);\n  --icon-size-lg: var(--xs-icon-size-lg);\n  --icon-stroke-width: var(--xs-icon-stroke-width);\n}\n';

// plugins/xiaosu-workbench/client/src/styles.css
var styles_default = `/* 小塑 AI 工作台 — Client 样式。仅使用设计令牌 --xs-*（来源：设计规范/design-tokens.json）。\r
   类名前缀统一 xs-；浅色主题；无旧色值。 */\r
\r
.xs-app,\r
.xs-app *,\r
.xs-app *::before,\r
.xs-app *::after {\r
  box-sizing: border-box;\r
}\r
\r
.xs-app {\r
  font-family: var(--xs-typography-family-sans);\r
  font-size: var(--xs-typography-scale-body-font-size);\r
  line-height: var(--xs-typography-scale-body-line-height);\r
  font-weight: var(--xs-typography-scale-body-font-weight);\r
  color: var(--xs-color-text-primary);\r
  background: var(--xs-color-bg-page);\r
  /* DSH 主面板是固定高度、overflow:hidden 的 flex 容器；\r
     小塑根节点必须自行填满高度并在内部滚动，不能只依赖文档滚动。 */\r
  display: flex;\r
  flex-direction: column;\r
  flex: 1 1 0%;\r
  height: 100%;\r
  max-height: 100%;\r
  min-height: 0;\r
  overflow-x: hidden;\r
  overflow-y: auto;\r
  overscroll-behavior: contain;\r
  text-align: left;\r
  -webkit-font-smoothing: antialiased;\r
  position: relative;\r
}\r
\r
.xs-app h1,\r
.xs-app h2,\r
.xs-app h3,\r
.xs-app h4,\r
.xs-app p,\r
.xs-app ul,\r
.xs-app ol,\r
.xs-app dl,\r
.xs-app dd,\r
.xs-app figure {\r
  margin: 0;\r
}\r
\r
.xs-app ul,\r
.xs-app ol {\r
  padding: 0;\r
  list-style: none;\r
}\r
\r
.xs-app :where(a) {\r
  color: var(--xs-color-link);\r
  text-decoration: none;\r
}\r
\r
.xs-app :where(a):hover {\r
  text-decoration: underline;\r
  text-decoration-color: var(--xs-color-cobalt);\r
  text-decoration-thickness: 2px;\r
  text-underline-offset: 2px;\r
}\r
\r
.xs-app :where(button, input, select, textarea) {\r
  font: inherit;\r
}\r
\r
.xs-app :where(button, input, select, textarea) {\r
  color: inherit;\r
}\r
\r
.xs-app :focus-visible {\r
  outline: var(--xs-focus-ring-width) var(--xs-focus-ring-style) var(--xs-focus-ring-color);\r
  outline-offset: var(--xs-focus-ring-offset);\r
}\r
\r
.xs-app :focus:not(:focus-visible) {\r
  outline: none;\r
}\r
\r
.xs-icon {\r
  flex: 0 0 auto;\r
  display: inline-block;\r
  vertical-align: middle;\r
}\r
\r
.xs-sr-only {\r
  position: absolute !important;\r
  width: 1px;\r
  height: 1px;\r
  padding: 0;\r
  margin: -1px;\r
  overflow: hidden;\r
  clip: rect(0, 0, 0, 0);\r
  white-space: nowrap;\r
  border: 0;\r
}\r
\r
.xs-modal-open,\r
.xs-modal-open body {\r
  overflow: hidden;\r
}\r
\r
/* 弹窗打开时锁定的是 .xs-app 内部滚动容器，而不是文档滚动。 */\r
html.xs-modal-open .xs-app {\r
  overflow: hidden;\r
}\r
\r
/* ---------- 通用布局工具 ---------- */\r
\r
.xs-row {\r
  display: flex;\r
  align-items: center;\r
  gap: var(--xs-spacing-8);\r
  flex-wrap: wrap;\r
}\r
\r
.xs-row--between {\r
  justify-content: space-between;\r
}\r
\r
.xs-row--nowrap {\r
  flex-wrap: nowrap;\r
}\r
\r
.xs-row--top {\r
  align-items: flex-start;\r
}\r
\r
.xs-row--tight {\r
  gap: var(--xs-spacing-4);\r
}\r
\r
.xs-row--loose {\r
  gap: var(--xs-spacing-16);\r
}\r
\r
.xs-col {\r
  display: flex;\r
  flex-direction: column;\r
  gap: var(--xs-spacing-8);\r
}\r
\r
.xs-col--tight {\r
  gap: var(--xs-spacing-4);\r
}\r
\r
.xs-col--loose {\r
  gap: var(--xs-spacing-16);\r
}\r
\r
.xs-grow {\r
  flex: 1 1 auto;\r
  min-width: 0;\r
}\r
\r
.xs-stack > * + * {\r
  margin-top: var(--xs-spacing-24);\r
}\r
\r
.xs-stack--sm > * + * {\r
  margin-top: var(--xs-spacing-12);\r
}\r
\r
.xs-stack--lg > * + * {\r
  margin-top: var(--xs-spacing-32);\r
}\r
\r
.xs-muted {\r
  color: var(--xs-color-text-secondary);\r
}\r
\r
.xs-tertiary {\r
  color: var(--xs-color-text-tertiary);\r
}\r
\r
.xs-small {\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
  line-height: var(--xs-typography-scale-caption-line-height);\r
}\r
\r
.xs-mono {\r
  font-family: var(--xs-typography-family-mono);\r
  font-variant-numeric: tabular-nums;\r
}\r
\r
.xs-strong {\r
  font-weight: var(--xs-typography-weight-semibold);\r
}\r
\r
.xs-eyebrow {\r
  font-family: var(--xs-typography-scale-eyebrow-font-family);\r
  font-size: var(--xs-typography-scale-eyebrow-font-size);\r
  line-height: var(--xs-typography-scale-eyebrow-line-height);\r
  font-weight: var(--xs-typography-scale-eyebrow-font-weight);\r
  letter-spacing: var(--xs-typography-scale-eyebrow-letter-spacing);\r
  text-transform: uppercase;\r
  color: var(--xs-color-text-secondary);\r
}\r
\r
.xs-clamp-1,\r
.xs-clamp-2,\r
.xs-clamp-3 {\r
  display: -webkit-box;\r
  -webkit-box-orient: vertical;\r
  overflow: hidden;\r
  overflow-wrap: anywhere;\r
}\r
.xs-clamp-1 {\r
  -webkit-line-clamp: 1;\r
  line-clamp: 1;\r
}\r
.xs-clamp-2 {\r
  -webkit-line-clamp: 2;\r
  line-clamp: 2;\r
}\r
.xs-clamp-3 {\r
  -webkit-line-clamp: 3;\r
  line-clamp: 3;\r
}\r
\r
.xs-pre {\r
  white-space: pre-wrap;\r
  overflow-wrap: anywhere;\r
  font-family: var(--xs-typography-family-mono);\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
  line-height: var(--xs-typography-scale-caption-line-height);\r
  background: var(--xs-color-bg-subtle);\r
  border: 1px solid var(--xs-color-border-subtle);\r
  border-radius: var(--xs-radius-md);\r
  padding: var(--xs-spacing-12);\r
  max-height: 240px;\r
  overflow: auto;\r
}\r
\r
.xs-divider {\r
  height: 1px;\r
  background: var(--xs-color-border-subtle);\r
  border: 0;\r
  margin: var(--xs-spacing-16) 0;\r
}\r
\r
.xs-nowrap {\r
  white-space: nowrap;\r
}\r
\r
/* ---------- 顶部导航 ---------- */\r
\r
.xs-topbar {\r
  position: sticky;\r
  top: 0;\r
  z-index: var(--xs-z-index-nav);\r
  height: var(--xs-layout-top-nav-height);\r
  flex: 0 0 auto;\r
  background: var(--xs-color-bg-page);\r
  border-bottom: 1px solid var(--xs-color-border-subtle);\r
}\r
\r
.xs-topbar__inner {\r
  height: 100%;\r
  display: flex;\r
  align-items: center;\r
  gap: var(--xs-spacing-20);\r
  padding: 0 var(--xs-spacing-24);\r
  max-width: 1680px;\r
  margin: 0 auto;\r
}\r
\r
.xs-brand {\r
  display: inline-flex;\r
  align-items: center;\r
  gap: var(--xs-spacing-8);\r
  color: var(--xs-color-text-primary);\r
  font-size: var(--xs-typography-scale-card-title-font-size);\r
  line-height: var(--xs-typography-scale-card-title-line-height);\r
  font-weight: var(--xs-typography-scale-card-title-font-weight);\r
  white-space: nowrap;\r
  text-decoration: none;\r
  flex: 0 0 auto;\r
}\r
\r
.xs-brand:hover {\r
  text-decoration: none;\r
  color: var(--xs-color-text-primary);\r
}\r
\r
.xs-brandmark {\r
  flex: 0 0 auto;\r
  display: inline-block;\r
  vertical-align: middle;\r
  color: var(--xs-color-brand);\r
}\r
\r
.xs-brand__name {\r
  letter-spacing: var(--xs-typography-letter-spacing-tight);\r
}\r
\r
.xs-brand__tag {\r
  font-family: var(--xs-typography-family-mono);\r
  font-size: 10px;\r
  color: var(--xs-color-text-tertiary);\r
  background: var(--xs-color-bg-subtle);\r
  border-radius: var(--xs-radius-pill);\r
  padding: 2px 7px;\r
  font-weight: var(--xs-typography-weight-medium);\r
}\r
\r
.xs-nav {\r
  display: flex;\r
  align-items: center;\r
  gap: var(--xs-spacing-4);\r
  min-width: 0;\r
  flex: 1 1 auto;\r
  overflow-x: auto;\r
  scrollbar-width: none;\r
  -ms-overflow-style: none;\r
}\r
\r
.xs-nav::-webkit-scrollbar {\r
  display: none;\r
}\r
\r
.xs-nav__item {\r
  position: relative;\r
  display: inline-flex;\r
  align-items: center;\r
  gap: var(--xs-spacing-8);\r
  height: 44px;\r
  padding: 0 var(--xs-spacing-12);\r
  border-radius: var(--xs-radius-md);\r
  font-size: var(--xs-typography-scale-nav-item-font-size);\r
  line-height: var(--xs-typography-scale-nav-item-line-height);\r
  font-weight: var(--xs-typography-scale-nav-item-font-weight);\r
  color: var(--xs-color-text-secondary);\r
  white-space: nowrap;\r
  text-decoration: none;\r
  flex: 0 0 auto;\r
  transition: background-color var(--xs-motion-duration-fast) var(--xs-motion-easing), color var(--xs-motion-duration-fast) var(--xs-motion-easing);\r
}\r
\r
.xs-nav__item:hover {\r
  background: var(--xs-color-bg-subtle);\r
  color: var(--xs-color-text-primary);\r
  text-decoration: none;\r
}\r
\r
.xs-nav__item[aria-current='page'] {\r
  background: var(--xs-color-bg-subtle);\r
  color: var(--xs-color-text-primary);\r
  font-weight: var(--xs-typography-scale-nav-item-active-font-weight);\r
}\r
\r
.xs-nav__item[aria-current='page']::after {\r
  content: '';\r
  position: absolute;\r
  left: var(--xs-spacing-12);\r
  right: var(--xs-spacing-12);\r
  bottom: 3px;\r
  height: 3px;\r
  border-radius: var(--xs-radius-pill);\r
  background: var(--xs-color-brand);\r
}\r
\r
.xs-topbar__utils {\r
  display: flex;\r
  align-items: center;\r
  gap: var(--xs-spacing-4);\r
  flex: 0 0 auto;\r
  position: relative;\r
}\r
\r
.xs-demo-pill {\r
  display: inline-flex;\r
  align-items: center;\r
  gap: 6px;\r
  height: 26px;\r
  padding: 0 10px;\r
  border-radius: var(--xs-radius-pill);\r
  background: var(--xs-color-warning-soft);\r
  color: var(--xs-color-warning);\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
  font-weight: var(--xs-typography-scale-label-font-weight);\r
  white-space: nowrap;\r
}\r
\r
.xs-topsearch {\r
  display: flex;\r
  align-items: center;\r
  gap: 4px;\r
  background: var(--xs-color-bg-subtle);\r
  border: 1px solid var(--xs-color-border-subtle);\r
  border-radius: var(--xs-radius-pill);\r
  padding: 2px 4px 2px 10px;\r
  transition: border-color var(--xs-motion-duration-fast) var(--xs-motion-easing);\r
}\r
\r
.xs-topsearch:focus-within {\r
  border-color: var(--xs-color-cobalt);\r
}\r
\r
.xs-topsearch input {\r
  border: 0;\r
  background: transparent;\r
  height: 30px;\r
  width: 150px;\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
  outline: none;\r
  min-width: 0;\r
}\r
\r
.xs-topsearch input::placeholder {\r
  color: var(--xs-color-text-tertiary);\r
}\r
\r
.xs-topsearch__btn {\r
  border: 0;\r
  background: transparent;\r
  width: 28px;\r
  height: 28px;\r
  border-radius: var(--xs-radius-pill);\r
  display: inline-flex;\r
  align-items: center;\r
  justify-content: center;\r
  color: var(--xs-color-text-secondary);\r
  cursor: pointer;\r
}\r
\r
.xs-topsearch__btn:hover {\r
  background: var(--xs-color-bg-pressed);\r
  color: var(--xs-color-text-primary);\r
}\r
\r
.xs-icon-btn {\r
  display: inline-flex;\r
  align-items: center;\r
  justify-content: center;\r
  width: 36px;\r
  height: 36px;\r
  border-radius: var(--xs-radius-md);\r
  border: 1px solid transparent;\r
  background: transparent;\r
  color: var(--xs-color-text-secondary);\r
  cursor: pointer;\r
  position: relative;\r
  flex: 0 0 auto;\r
  transition: background-color var(--xs-motion-duration-fast) var(--xs-motion-easing), color var(--xs-motion-duration-fast) var(--xs-motion-easing);\r
}\r
\r
.xs-icon-btn:hover {\r
  background: var(--xs-color-bg-subtle);\r
  color: var(--xs-color-text-primary);\r
}\r
\r
.xs-icon-btn:active {\r
  background: var(--xs-color-bg-pressed);\r
}\r
\r
.xs-icon-btn:disabled {\r
  color: var(--xs-color-text-tertiary);\r
  cursor: not-allowed;\r
  background: transparent;\r
}\r
\r
.xs-icon-btn--solid {\r
  border-color: var(--xs-color-border);\r
  background: var(--xs-color-bg-page);\r
}\r
\r
.xs-icon-btn__dot {\r
  position: absolute;\r
  top: 6px;\r
  right: 6px;\r
  min-width: 16px;\r
  height: 16px;\r
  padding: 0 4px;\r
  border-radius: var(--xs-radius-pill);\r
  background: var(--xs-color-danger);\r
  color: var(--xs-color-text-inverse);\r
  font-size: 10px;\r
  line-height: 16px;\r
  font-weight: var(--xs-typography-weight-bold);\r
  text-align: center;\r
}\r
\r
.xs-user-btn {\r
  display: inline-flex;\r
  align-items: center;\r
  gap: var(--xs-spacing-8);\r
  height: 44px;\r
  padding: 0 var(--xs-spacing-8);\r
  border: 1px solid transparent;\r
  border-radius: var(--xs-radius-pill);\r
  background: transparent;\r
  cursor: pointer;\r
  color: var(--xs-color-text-primary);\r
}\r
\r
.xs-user-btn:hover {\r
  background: var(--xs-color-bg-subtle);\r
}\r
\r
.xs-user-btn__name {\r
  font-size: var(--xs-typography-scale-label-font-size);\r
  font-weight: var(--xs-typography-scale-label-font-weight);\r
  max-width: 110px;\r
  overflow: hidden;\r
  text-overflow: ellipsis;\r
  white-space: nowrap;\r
}\r
\r
.xs-avatar {\r
  display: inline-flex;\r
  align-items: center;\r
  justify-content: center;\r
  border-radius: var(--xs-radius-pill);\r
  background: var(--xs-color-brand);\r
  color: var(--xs-color-text-inverse);\r
  font-weight: var(--xs-typography-weight-semibold);\r
  flex: 0 0 auto;\r
  line-height: 1;\r
  letter-spacing: 0;\r
}\r
\r
.xs-avatar--soft {\r
  background: var(--xs-color-bg-subtle);\r
  color: var(--xs-color-text-primary);\r
}\r
\r
/* 弹出层（通知 / 用户菜单） */\r
.xs-popover {\r
  position: absolute;\r
  top: calc(100% + 10px);\r
  right: 0;\r
  z-index: var(--xs-z-index-dialog);\r
  background: var(--xs-color-bg-page);\r
  border: 1px solid var(--xs-color-border-subtle);\r
  border-radius: var(--xs-radius-lg);\r
  box-shadow: var(--xs-shadow-raised);\r
  min-width: 280px;\r
  max-width: min(400px, calc(100vw - 24px));\r
  padding: var(--xs-spacing-8);\r
  text-align: left;\r
}\r
\r
.xs-popover__head {\r
  display: flex;\r
  align-items: center;\r
  justify-content: space-between;\r
  gap: var(--xs-spacing-8);\r
  padding: var(--xs-spacing-8) var(--xs-spacing-12);\r
}\r
\r
.xs-popover__title {\r
  font-size: var(--xs-typography-scale-label-font-size);\r
  font-weight: var(--xs-typography-weight-semibold);\r
}\r
\r
.xs-popover__item {\r
  display: flex;\r
  align-items: center;\r
  gap: var(--xs-spacing-8);\r
  width: 100%;\r
  min-height: 44px;\r
  padding: var(--xs-spacing-8) var(--xs-spacing-12);\r
  border: 0;\r
  border-radius: var(--xs-radius-md);\r
  background: transparent;\r
  text-align: left;\r
  cursor: pointer;\r
  color: var(--xs-color-text-primary);\r
}\r
\r
.xs-popover__item:hover {\r
  background: var(--xs-color-bg-subtle);\r
}\r
\r
.xs-popover__item[aria-checked='true'] {\r
  background: var(--xs-color-bg-subtle);\r
  font-weight: var(--xs-typography-weight-semibold);\r
}\r
\r
.xs-popover__meta {\r
  display: block;\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
  color: var(--xs-color-text-secondary);\r
}\r
\r
.xs-notif-item {\r
  display: block;\r
  width: 100%;\r
  text-align: left;\r
  padding: var(--xs-spacing-12);\r
  border: 0;\r
  border-radius: var(--xs-radius-md);\r
  background: transparent;\r
  cursor: pointer;\r
}\r
\r
.xs-notif-item:hover {\r
  background: var(--xs-color-bg-subtle);\r
}\r
\r
.xs-notif-item--unread {\r
  background: var(--xs-color-cobalt-soft);\r
}\r
\r
.xs-notif-item__title {\r
  font-size: var(--xs-typography-scale-label-font-size);\r
  font-weight: var(--xs-typography-weight-semibold);\r
}\r
\r
.xs-notif-item__body {\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
  color: var(--xs-color-text-secondary);\r
  line-height: var(--xs-typography-scale-caption-line-height);\r
  overflow-wrap: anywhere;\r
}\r
\r
.xs-notif-item__time {\r
  font-size: 11px;\r
  color: var(--xs-color-text-tertiary);\r
  margin-top: 2px;\r
}\r
\r
.xs-popover__list {\r
  max-height: 380px;\r
  overflow-y: auto;\r
}\r
\r
.xs-popover__foot {\r
  padding: var(--xs-spacing-8) var(--xs-spacing-12);\r
  border-top: 1px solid var(--xs-color-border-subtle);\r
  margin-top: var(--xs-spacing-4);\r
}\r
\r
/* 演示/离线横幅 */\r
.xs-api-banner {\r
  background: var(--xs-color-danger-soft);\r
  color: var(--xs-color-danger);\r
  border-bottom: 1px solid var(--xs-color-border-subtle);\r
  padding: var(--xs-spacing-8) var(--xs-spacing-24);\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
  display: flex;\r
  align-items: center;\r
  justify-content: center;\r
  gap: var(--xs-spacing-8);\r
  flex-wrap: wrap;\r
  text-align: center;\r
}\r
\r
.xs-demo-banner {\r
  background: var(--xs-color-warning-soft);\r
  color: var(--xs-color-warning);\r
  padding: var(--xs-spacing-8) var(--xs-spacing-16);\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
  font-weight: var(--xs-typography-weight-medium);\r
  display: flex;\r
  align-items: center;\r
  justify-content: center;\r
  gap: var(--xs-spacing-8);\r
  flex-wrap: wrap;\r
}\r
\r
/* ---------- 主体 ---------- */\r
\r
.xs-main {\r
  max-width: var(--xs-layout-content-max-width);\r
  margin: 0 auto;\r
  padding: var(--xs-spacing-24) var(--xs-layout-page-safe-x) var(--xs-spacing-48);\r
  flex: 1 0 auto;\r
  /* 纵向 flex 中 auto 外边距会取消 stretch；显式占满宽度，避免内容较少时整页收缩居中。 */\r
  width: 100%;\r
  min-width: 0;\r
  outline: none;\r
}\r
\r
.xs-footer {\r
  max-width: var(--xs-layout-content-max-width);\r
  margin: 0 auto;\r
  padding: 0 var(--xs-layout-page-safe-x) var(--xs-spacing-32);\r
  flex: 0 0 auto;\r
  width: 100%;\r
  color: var(--xs-color-text-tertiary);\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
}\r
\r
.xs-footer__inner {\r
  border-top: 1px solid var(--xs-color-border-subtle);\r
  padding-top: var(--xs-spacing-16);\r
  display: flex;\r
  justify-content: space-between;\r
  gap: var(--xs-spacing-16);\r
  flex-wrap: wrap;\r
}\r
\r
.xs-skip-link {\r
  position: absolute;\r
  left: var(--xs-spacing-16);\r
  top: -60px;\r
  z-index: var(--xs-z-index-skip-link);\r
  background: var(--xs-color-brand);\r
  color: var(--xs-color-text-inverse);\r
  padding: 10px 16px;\r
  border-radius: var(--xs-radius-md);\r
  font-weight: var(--xs-typography-weight-semibold);\r
}\r
\r
.xs-skip-link:focus {\r
  top: var(--xs-spacing-8);\r
  color: var(--xs-color-text-inverse);\r
}\r
\r
/* ---------- 页头 ---------- */\r
\r
.xs-page-header {\r
  display: flex;\r
  align-items: flex-end;\r
  justify-content: space-between;\r
  gap: var(--xs-spacing-16);\r
  margin-bottom: var(--xs-spacing-24);\r
  flex-wrap: wrap;\r
}\r
\r
.xs-page-header__main {\r
  min-width: 0;\r
  flex: 1 1 320px;\r
  max-width: 860px;\r
}\r
\r
.xs-page-header__title {\r
  font-size: var(--xs-typography-scale-h1-font-size);\r
  line-height: var(--xs-typography-scale-h1-line-height);\r
  font-weight: var(--xs-typography-scale-h1-font-weight);\r
  letter-spacing: var(--xs-typography-letter-spacing-tight);\r
  margin-top: 2px;\r
}\r
\r
.xs-page-header__desc {\r
  color: var(--xs-color-text-secondary);\r
  margin-top: var(--xs-spacing-4);\r
  max-width: 76ch;\r
}\r
\r
.xs-page-header__actions {\r
  display: flex;\r
  align-items: center;\r
  gap: var(--xs-spacing-8);\r
  flex-wrap: wrap;\r
  flex: 0 0 auto;\r
}\r
\r
.xs-back {\r
  display: inline-flex;\r
  align-items: center;\r
  gap: 4px;\r
  border: 0;\r
  background: transparent;\r
  color: var(--xs-color-text-secondary);\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
  padding: 2px 4px 2px 0;\r
  margin-bottom: 4px;\r
  cursor: pointer;\r
  border-radius: var(--xs-radius-sm);\r
}\r
\r
.xs-back:hover {\r
  color: var(--xs-color-text-primary);\r
}\r
\r
/* ---------- 按钮 ---------- */\r
\r
.xs-btn {\r
  display: inline-flex;\r
  align-items: center;\r
  justify-content: center;\r
  gap: var(--xs-typography-scale-button-font-size);\r
  gap: var(--xs-spacing-8);\r
  height: var(--xs-touch-target-button-height);\r
  min-height: 36px;\r
  padding: 0 var(--xs-spacing-16);\r
  border: 1px solid transparent;\r
  border-radius: var(--xs-radius-md);\r
  background: transparent;\r
  color: var(--xs-color-text-primary);\r
  font-size: var(--xs-typography-scale-button-font-size);\r
  line-height: var(--xs-typography-scale-button-line-height);\r
  font-weight: var(--xs-typography-scale-button-font-weight);\r
  cursor: pointer;\r
  white-space: nowrap;\r
  text-decoration: none;\r
  transition: background-color var(--xs-motion-duration-fast) var(--xs-motion-easing), border-color var(--xs-motion-duration-fast) var(--xs-motion-easing), color var(--xs-motion-duration-fast) var(--xs-motion-easing), box-shadow var(--xs-motion-duration-fast) var(--xs-motion-easing);\r
}\r
\r
.xs-btn:hover {\r
  text-decoration: none;\r
}\r
\r
.xs-btn--primary {\r
  background: var(--xs-color-brand);\r
  border-color: var(--xs-color-brand);\r
  color: var(--xs-color-text-inverse);\r
}\r
\r
.xs-btn--primary:hover {\r
  background: var(--xs-color-brand-hover);\r
  border-color: var(--xs-color-brand-hover);\r
  color: var(--xs-color-text-inverse);\r
}\r
\r
.xs-btn--primary:active {\r
  background: var(--xs-color-brand-hover);\r
}\r
\r
.xs-btn--secondary {\r
  background: var(--xs-color-bg-page);\r
  border-color: var(--xs-color-border);\r
  color: var(--xs-color-text-primary);\r
}\r
\r
.xs-btn--secondary:hover {\r
  background: var(--xs-color-bg-subtle);\r
  border-color: var(--xs-color-text-secondary);\r
}\r
\r
.xs-btn--secondary:active {\r
  background: var(--xs-color-bg-pressed);\r
}\r
\r
.xs-btn--ghost {\r
  background: transparent;\r
  border-color: transparent;\r
  color: var(--xs-color-text-primary);\r
}\r
\r
.xs-btn--ghost:hover {\r
  background: var(--xs-color-bg-subtle);\r
}\r
\r
.xs-btn--ghost:active {\r
  background: var(--xs-color-bg-pressed);\r
}\r
\r
.xs-btn--danger {\r
  background: var(--xs-color-danger);\r
  border-color: var(--xs-color-danger);\r
  color: var(--xs-color-text-inverse);\r
}\r
\r
.xs-btn--danger:hover {\r
  background: var(--xs-color-danger-hover);\r
  border-color: var(--xs-color-danger-hover);\r
  color: var(--xs-color-text-inverse);\r
}\r
\r
.xs-btn--danger:active {\r
  background: var(--xs-color-danger-active);\r
  border-color: var(--xs-color-danger-active);\r
}\r
\r
.xs-btn--danger-ghost {\r
  background: transparent;\r
  border-color: var(--xs-color-border-subtle);\r
  color: var(--xs-color-danger);\r
}\r
\r
.xs-btn--danger-ghost:hover {\r
  background: var(--xs-color-danger-soft);\r
}\r
\r
.xs-btn--link {\r
  background: transparent;\r
  border-color: transparent;\r
  color: var(--xs-color-link);\r
  padding: 0 2px;\r
  height: auto;\r
  min-height: 24px;\r
  text-decoration: underline;\r
  text-underline-offset: 2px;\r
}\r
\r
.xs-btn--link:hover {\r
  text-decoration-thickness: 2px;\r
  text-decoration-color: var(--xs-color-cobalt);\r
}\r
\r
.xs-btn--compact {\r
  height: var(--xs-touch-target-button-height-compact);\r
  min-height: 32px;\r
  padding: 0 var(--xs-spacing-12);\r
  font-size: 13px;\r
}\r
\r
.xs-btn:disabled,\r
.xs-btn[aria-busy='true'] {\r
  background: var(--xs-color-bg-subtle);\r
  border-color: var(--xs-color-border-subtle);\r
  color: var(--xs-color-text-tertiary);\r
  cursor: not-allowed;\r
}\r
\r
.xs-btn__label {\r
  display: inline-block;\r
}\r
\r
.xs-spinner {\r
  display: inline-block;\r
  border-radius: var(--xs-radius-pill);\r
  border: 2px solid var(--xs-color-border-subtle);\r
  border-top-color: currentColor;\r
  animation: xs-spin 0.7s linear infinite;\r
  flex: 0 0 auto;\r
  vertical-align: middle;\r
}\r
\r
.xs-btn--primary .xs-spinner,\r
.xs-btn--danger .xs-spinner {\r
  border-color: var(--xs-color-text-tertiary);\r
  border-top-color: var(--xs-color-text-inverse);\r
}\r
\r
@keyframes xs-spin {\r
  to {\r
    transform: rotate(360deg);\r
  }\r
}\r
\r
/* ---------- 徽标 / 标签 / 胶囊 ---------- */\r
\r
.xs-badge {\r
  display: inline-flex;\r
  align-items: center;\r
  gap: 5px;\r
  height: 24px;\r
  padding: 0 10px;\r
  border-radius: var(--xs-radius-pill);\r
  font-size: var(--xs-typography-scale-badge-font-size);\r
  line-height: var(--xs-typography-scale-badge-line-height);\r
  font-weight: var(--xs-typography-scale-badge-font-weight);\r
  background: var(--xs-color-bg-subtle);\r
  color: var(--xs-color-text-secondary);\r
  white-space: nowrap;\r
  max-width: 100%;\r
}\r
\r
.xs-badge > span:last-child {\r
  overflow: hidden;\r
  text-overflow: ellipsis;\r
}\r
\r
.xs-badge__dot {\r
  width: 6px;\r
  height: 6px;\r
  border-radius: var(--xs-radius-pill);\r
  background: currentColor;\r
  flex: 0 0 auto;\r
}\r
\r
.xs-badge--success {\r
  background: var(--xs-color-success-soft);\r
  color: var(--xs-color-success);\r
}\r
.xs-badge--warning {\r
  background: var(--xs-color-warning-soft);\r
  color: var(--xs-color-warning);\r
}\r
.xs-badge--danger {\r
  background: var(--xs-color-danger-soft);\r
  color: var(--xs-color-danger);\r
}\r
.xs-badge--info {\r
  background: var(--xs-color-info-soft);\r
  color: var(--xs-color-info);\r
}\r
.xs-badge--accent {\r
  background: var(--xs-color-accent-soft);\r
  color: var(--xs-color-accent-text);\r
}\r
.xs-badge--neutral {\r
  background: var(--xs-color-bg-subtle);\r
  color: var(--xs-color-text-secondary);\r
}\r
\r
.xs-tag {\r
  display: inline-flex;\r
  align-items: center;\r
  gap: 4px;\r
  padding: 1px 8px;\r
  border-radius: var(--xs-radius-sm);\r
  border: 1px solid var(--xs-color-border-subtle);\r
  background: var(--xs-color-bg-subtle);\r
  color: var(--xs-color-text-secondary);\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
  line-height: var(--xs-typography-scale-caption-line-height);\r
  white-space: nowrap;\r
}\r
\r
.xs-tag--danger {\r
  background: var(--xs-color-danger-soft);\r
  border-color: transparent;\r
  color: var(--xs-color-danger);\r
}\r
.xs-tag--warning {\r
  background: var(--xs-color-warning-soft);\r
  border-color: transparent;\r
  color: var(--xs-color-warning);\r
}\r
.xs-tag--success {\r
  background: var(--xs-color-success-soft);\r
  border-color: transparent;\r
  color: var(--xs-color-success);\r
}\r
.xs-tag--info {\r
  background: var(--xs-color-info-soft);\r
  border-color: transparent;\r
  color: var(--xs-color-info);\r
}\r
.xs-tag--accent {\r
  background: var(--xs-color-accent-soft);\r
  border-color: transparent;\r
  color: var(--xs-color-accent-text);\r
}\r
\r
.xs-pill {\r
  display: inline-flex;\r
  align-items: center;\r
  justify-content: center;\r
  gap: var(--xs-spacing-4);\r
  height: 36px;\r
  padding: 0 var(--xs-spacing-16);\r
  border-radius: var(--xs-radius-pill);\r
  border: 1px solid transparent;\r
  background: var(--xs-color-bg-subtle);\r
  color: var(--xs-color-text-secondary);\r
  font-size: var(--xs-typography-scale-label-font-size);\r
  font-weight: var(--xs-typography-scale-label-font-weight);\r
  cursor: pointer;\r
  white-space: nowrap;\r
  transition: background-color var(--xs-motion-duration-fast) var(--xs-motion-easing), color var(--xs-motion-duration-fast) var(--xs-motion-easing);\r
}\r
\r
.xs-pill:hover {\r
  background: var(--xs-color-bg-pressed);\r
  color: var(--xs-color-text-primary);\r
}\r
\r
.xs-pill--selected,\r
.xs-pill[aria-pressed='true'] {\r
  background: var(--xs-color-brand);\r
  color: var(--xs-color-text-inverse);\r
}\r
\r
.xs-pill--selected:hover,\r
.xs-pill[aria-pressed='true']:hover {\r
  background: var(--xs-color-brand-hover);\r
  color: var(--xs-color-text-inverse);\r
}\r
\r
.xs-pill__count {\r
  font-family: var(--xs-typography-family-mono);\r
  font-size: 12px;\r
  opacity: 0.8;\r
}\r
\r
/* ---------- 表单 ---------- */\r
\r
.xs-field {\r
  display: flex;\r
  flex-direction: column;\r
  gap: 6px;\r
  margin-bottom: var(--xs-spacing-16);\r
  min-width: 0;\r
}\r
\r
.xs-field__top {\r
  display: flex;\r
  align-items: center;\r
  justify-content: space-between;\r
  gap: var(--xs-spacing-8);\r
}\r
\r
.xs-field__label {\r
  font-size: var(--xs-typography-scale-label-font-size);\r
  line-height: var(--xs-typography-scale-label-line-height);\r
  font-weight: var(--xs-typography-scale-label-font-weight);\r
  color: var(--xs-color-text-primary);\r
}\r
\r
.xs-field__req {\r
  color: var(--xs-color-danger);\r
}\r
\r
.xs-field__hint {\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
  color: var(--xs-color-text-secondary);\r
  line-height: var(--xs-typography-scale-caption-line-height);\r
}\r
\r
.xs-field__error {\r
  display: flex;\r
  align-items: flex-start;\r
  gap: 4px;\r
  color: var(--xs-color-danger);\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
  line-height: var(--xs-typography-scale-caption-line-height);\r
}\r
\r
.xs-field__error .xs-icon {\r
  margin-top: 2px;\r
}\r
\r
.xs-input,\r
.xs-select,\r
.xs-textarea {\r
  width: 100%;\r
  min-height: var(--xs-touch-target-input-height-min);\r
  border: 1px solid var(--xs-color-border);\r
  border-radius: var(--xs-radius-md);\r
  background: var(--xs-color-bg-page);\r
  color: var(--xs-color-text-primary);\r
  padding: 0 var(--xs-spacing-12);\r
  font-size: var(--xs-typography-scale-body-font-size);\r
  line-height: var(--xs-typography-scale-body-line-height);\r
  transition: border-color var(--xs-motion-duration-fast) var(--xs-motion-easing), box-shadow var(--xs-motion-duration-fast) var(--xs-motion-easing);\r
}\r
\r
.xs-textarea {\r
  padding: 9px var(--xs-spacing-12);\r
  resize: vertical;\r
  min-height: 88px;\r
}\r
\r
.xs-select {\r
  padding-right: 26px;\r
  cursor: pointer;\r
}\r
\r
.xs-input::placeholder,\r
.xs-textarea::placeholder {\r
  color: var(--xs-color-text-tertiary);\r
}\r
\r
.xs-input:hover,\r
.xs-select:hover,\r
.xs-textarea:hover {\r
  border-color: var(--xs-color-text-secondary);\r
}\r
\r
.xs-input:focus,\r
.xs-select:focus,\r
.xs-textarea:focus {\r
  border-color: var(--xs-color-cobalt);\r
  outline: var(--xs-focus-ring-width) var(--xs-focus-ring-style) var(--xs-focus-ring-color);\r
  outline-offset: 1px;\r
}\r
\r
.xs-input[aria-invalid='true'],\r
.xs-select[aria-invalid='true'],\r
.xs-textarea[aria-invalid='true'] {\r
  border-color: var(--xs-color-danger);\r
}\r
\r
.xs-input:disabled,\r
.xs-select:disabled,\r
.xs-textarea:disabled {\r
  background: var(--xs-color-bg-subtle);\r
  color: var(--xs-color-text-tertiary);\r
  cursor: not-allowed;\r
}\r
\r
.xs-input--sm,\r
.xs-select--sm {\r
  min-height: 32px;\r
  height: 32px;\r
  font-size: 13px;\r
}\r
\r
.xs-input-wrap {\r
  display: flex;\r
  align-items: center;\r
  gap: var(--xs-spacing-8);\r
}\r
\r
.xs-check {\r
  display: inline-flex;\r
  align-items: flex-start;\r
  gap: var(--xs-spacing-8);\r
  font-size: var(--xs-typography-scale-body-font-size);\r
  cursor: pointer;\r
  padding: 4px 0;\r
}\r
\r
.xs-check input {\r
  width: 16px;\r
  height: 16px;\r
  margin: 2px 0 0;\r
  accent-color: var(--xs-color-brand);\r
  flex: 0 0 auto;\r
}\r
\r
.xs-check__label {\r
  display: flex;\r
  flex-direction: column;\r
  gap: 2px;\r
  min-width: 0;\r
}\r
\r
.xs-check__hint {\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
  color: var(--xs-color-text-secondary);\r
}\r
\r
.xs-check.is-disabled {\r
  color: var(--xs-color-text-tertiary);\r
  cursor: not-allowed;\r
}\r
\r
.xs-switch {\r
  display: inline-flex;\r
  align-items: center;\r
  gap: var(--xs-spacing-8);\r
  cursor: pointer;\r
  min-height: 36px;\r
}\r
\r
.xs-switch__input {\r
  position: absolute;\r
  opacity: 0;\r
  width: 1px;\r
  height: 1px;\r
}\r
\r
.xs-switch__track {\r
  width: 40px;\r
  height: 24px;\r
  border-radius: var(--xs-radius-pill);\r
  background: var(--xs-color-border);\r
  position: relative;\r
  transition: background-color var(--xs-motion-duration-fast) var(--xs-motion-easing);\r
  flex: 0 0 auto;\r
}\r
\r
.xs-switch__thumb {\r
  position: absolute;\r
  top: 3px;\r
  left: 3px;\r
  width: 18px;\r
  height: 18px;\r
  border-radius: var(--xs-radius-pill);\r
  background: var(--xs-color-bg-page);\r
  transition: transform var(--xs-motion-duration-fast) var(--xs-motion-easing);\r
  box-shadow: 0 1px 2px rgba(20, 20, 20, 0.2);\r
}\r
\r
.xs-switch__input:checked + .xs-switch__track {\r
  background: var(--xs-color-brand);\r
}\r
\r
.xs-switch__input:checked + .xs-switch__track .xs-switch__thumb {\r
  transform: translateX(16px);\r
}\r
\r
.xs-switch__input:focus-visible + .xs-switch__track {\r
  outline: var(--xs-focus-ring-width) var(--xs-focus-ring-style) var(--xs-focus-ring-color);\r
  outline-offset: var(--xs-focus-ring-offset);\r
}\r
\r
.xs-switch__label {\r
  font-size: var(--xs-typography-scale-body-font-size);\r
}\r
\r
.xs-switch.is-disabled {\r
  opacity: 0.6;\r
  cursor: not-allowed;\r
}\r
\r
.xs-form-grid {\r
  display: grid;\r
  grid-template-columns: repeat(2, minmax(0, 1fr));\r
  gap: 0 var(--xs-spacing-16);\r
}\r
\r
.xs-form-grid--3 {\r
  grid-template-columns: repeat(3, minmax(0, 1fr));\r
}\r
\r
.xs-form-grid .xs-field--full {\r
  grid-column: 1 / -1;\r
}\r
\r
/* ---------- 卡片 / 页块 ---------- */\r
\r
.xs-card {\r
  background: var(--xs-color-bg-page);\r
  border: 1px solid var(--xs-color-border-subtle);\r
  border-radius: var(--xs-radius-lg);\r
  padding: var(--xs-spacing-24);\r
  box-shadow: var(--xs-shadow-card);\r
  min-width: 0;\r
}\r
\r
.xs-card--flush {\r
  padding: 0;\r
  overflow: hidden;\r
}\r
\r
.xs-card--subtle {\r
  background: var(--xs-color-bg-subtle);\r
  box-shadow: none;\r
}\r
\r
.xs-card__head {\r
  display: flex;\r
  align-items: flex-start;\r
  justify-content: space-between;\r
  gap: var(--xs-spacing-12);\r
  margin-bottom: var(--xs-spacing-16);\r
  flex-wrap: wrap;\r
}\r
\r
.xs-card__heading {\r
  min-width: 0;\r
}\r
\r
.xs-card__title {\r
  font-size: var(--xs-typography-scale-card-title-font-size);\r
  line-height: var(--xs-typography-scale-card-title-line-height);\r
  font-weight: var(--xs-typography-scale-card-title-font-weight);\r
}\r
\r
.xs-card__subtitle {\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
  line-height: var(--xs-typography-scale-caption-line-height);\r
  color: var(--xs-color-text-secondary);\r
  margin-top: 2px;\r
}\r
\r
.xs-card__actions {\r
  display: flex;\r
  align-items: center;\r
  gap: var(--xs-spacing-8);\r
  flex-wrap: wrap;\r
}\r
\r
.xs-section-title {\r
  display: flex;\r
  align-items: flex-end;\r
  justify-content: space-between;\r
  gap: var(--xs-spacing-12);\r
  margin-bottom: var(--xs-spacing-12);\r
  flex-wrap: wrap;\r
}\r
\r
.xs-section-title h2 {\r
  font-size: var(--xs-typography-scale-section-title-font-size);\r
  line-height: var(--xs-typography-scale-section-title-line-height);\r
  font-weight: var(--xs-typography-scale-section-title-font-weight);\r
}\r
\r
.xs-section-title p {\r
  color: var(--xs-color-text-secondary);\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
  margin-top: 2px;\r
}\r
\r
.xs-section-title__actions {\r
  display: flex;\r
  align-items: center;\r
  gap: var(--xs-spacing-8);\r
}\r
\r
/* ---------- 状态块 ---------- */\r
\r
.xs-loading-block {\r
  display: flex;\r
  flex-direction: column;\r
  gap: var(--xs-spacing-16);\r
  padding: var(--xs-spacing-8) 0;\r
}\r
\r
.xs-loading-block__row {\r
  display: flex;\r
  flex-direction: column;\r
  gap: var(--xs-spacing-8);\r
}\r
\r
.xs-skeleton {\r
  display: inline-block;\r
  background: var(--xs-color-bg-subtle);\r
  animation: xs-pulse 1.2s ease-in-out infinite;\r
  vertical-align: middle;\r
}\r
\r
@keyframes xs-pulse {\r
  0%,\r
  100% {\r
    opacity: 1;\r
  }\r
  50% {\r
    opacity: 0.55;\r
  }\r
}\r
\r
.xs-empty {\r
  display: flex;\r
  flex-direction: column;\r
  align-items: center;\r
  justify-content: center;\r
  text-align: center;\r
  padding: var(--xs-spacing-48) var(--xs-spacing-20);\r
  gap: var(--xs-spacing-8);\r
}\r
\r
.xs-empty--compact {\r
  padding: var(--xs-spacing-24) var(--xs-spacing-16);\r
}\r
\r
.xs-empty__icon {\r
  width: 48px;\r
  height: 48px;\r
  border-radius: var(--xs-radius-lg);\r
  background: var(--xs-color-bg-subtle);\r
  color: var(--xs-color-text-secondary);\r
  display: inline-flex;\r
  align-items: center;\r
  justify-content: center;\r
  margin-bottom: 4px;\r
}\r
\r
.xs-empty__title {\r
  font-size: var(--xs-typography-scale-card-title-font-size);\r
  line-height: var(--xs-typography-scale-card-title-line-height);\r
  font-weight: var(--xs-typography-scale-card-title-font-weight);\r
}\r
\r
.xs-empty__desc {\r
  color: var(--xs-color-text-secondary);\r
  max-width: 52ch;\r
  font-size: var(--xs-typography-scale-body-font-size);\r
}\r
\r
.xs-empty__action {\r
  margin-top: var(--xs-spacing-8);\r
  display: flex;\r
  gap: var(--xs-spacing-8);\r
  flex-wrap: wrap;\r
  justify-content: center;\r
}\r
\r
.xs-error-state {\r
  display: flex;\r
  gap: var(--xs-spacing-12);\r
  align-items: flex-start;\r
  padding: var(--xs-spacing-24);\r
  background: var(--xs-color-danger-soft);\r
  border: 1px solid var(--xs-color-border-subtle);\r
  border-left: 3px solid var(--xs-color-danger);\r
  border-radius: var(--xs-radius-md);\r
}\r
\r
.xs-error-state--compact {\r
  padding: var(--xs-spacing-12);\r
}\r
\r
.xs-error-state__icon {\r
  color: var(--xs-color-danger);\r
  flex: 0 0 auto;\r
  margin-top: 1px;\r
}\r
\r
.xs-error-state__body {\r
  min-width: 0;\r
  flex: 1 1 auto;\r
}\r
\r
.xs-error-state__title {\r
  font-weight: var(--xs-typography-weight-semibold);\r
  color: var(--xs-color-danger);\r
}\r
\r
.xs-error-state__msg {\r
  margin-top: 2px;\r
  color: var(--xs-color-text-primary);\r
  overflow-wrap: anywhere;\r
}\r
\r
.xs-error-state__meta {\r
  margin-top: 4px;\r
  font-family: var(--xs-typography-family-mono);\r
  font-size: 11px;\r
  color: var(--xs-color-text-secondary);\r
  overflow-wrap: anywhere;\r
}\r
\r
.xs-error-state__actions {\r
  margin-top: var(--xs-spacing-12);\r
  display: flex;\r
  gap: var(--xs-spacing-8);\r
  flex-wrap: wrap;\r
}\r
\r
.xs-notice {\r
  display: flex;\r
  align-items: flex-start;\r
  gap: var(--xs-spacing-8);\r
  padding: var(--xs-spacing-8) var(--xs-spacing-12);\r
  border-left: 3px solid var(--xs-color-info);\r
  background: var(--xs-color-info-soft);\r
  color: var(--xs-color-info);\r
  border-radius: var(--xs-radius-md);\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
  line-height: var(--xs-typography-scale-caption-line-height);\r
}\r
\r
.xs-notice--success {\r
  background: var(--xs-color-success-soft);\r
  border-left-color: var(--xs-color-success);\r
  color: var(--xs-color-success);\r
}\r
.xs-notice--warning {\r
  background: var(--xs-color-warning-soft);\r
  border-left-color: var(--xs-color-warning);\r
  color: var(--xs-color-warning);\r
}\r
.xs-notice--danger {\r
  background: var(--xs-color-danger-soft);\r
  border-left-color: var(--xs-color-danger);\r
  color: var(--xs-color-danger);\r
}\r
.xs-notice--neutral {\r
  background: var(--xs-color-bg-subtle);\r
  border-left-color: var(--xs-color-border);\r
  color: var(--xs-color-text-secondary);\r
}\r
\r
.xs-notice__icon {\r
  flex: 0 0 auto;\r
  margin-top: 1px;\r
}\r
\r
.xs-notice__body {\r
  flex: 1 1 auto;\r
  min-width: 0;\r
  color: var(--xs-color-text-primary);\r
}\r
\r
.xs-notice--danger .xs-notice__title {\r
  color: var(--xs-color-danger);\r
}\r
.xs-notice--warning .xs-notice__title {\r
  color: var(--xs-color-warning);\r
}\r
.xs-notice--success .xs-notice__title {\r
  color: var(--xs-color-success);\r
}\r
.xs-notice--info .xs-notice__title {\r
  color: var(--xs-color-info);\r
}\r
\r
.xs-notice__title {\r
  font-weight: var(--xs-typography-weight-semibold);\r
}\r
\r
.xs-notice__content {\r
  overflow-wrap: anywhere;\r
}\r
\r
.xs-notice__content a {\r
  font-weight: var(--xs-typography-weight-medium);\r
}\r
\r
.xs-notice__action {\r
  margin-top: var(--xs-spacing-8);\r
  display: flex;\r
  gap: var(--xs-spacing-8);\r
  flex-wrap: wrap;\r
}\r
\r
.xs-progress-wrap {\r
  min-width: 80px;\r
}\r
\r
.xs-progress-head {\r
  display: flex;\r
  justify-content: space-between;\r
  gap: var(--xs-spacing-8);\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
  line-height: var(--xs-typography-scale-caption-line-height);\r
  margin-bottom: 4px;\r
  color: var(--xs-color-text-secondary);\r
}\r
\r
.xs-progress-value {\r
  font-family: var(--xs-typography-family-mono);\r
  font-variant-numeric: tabular-nums;\r
  color: var(--xs-color-text-primary);\r
}\r
\r
.xs-progress {\r
  height: 6px;\r
  border-radius: var(--xs-radius-pill);\r
  background: var(--xs-color-bg-subtle);\r
  overflow: hidden;\r
  width: 100%;\r
}\r
\r
.xs-progress__bar {\r
  display: block;\r
  height: 100%;\r
  border-radius: var(--xs-radius-pill);\r
  background: var(--xs-color-cobalt);\r
  transition: width var(--xs-motion-duration-slow) var(--xs-motion-easing);\r
}\r
\r
.xs-progress--success .xs-progress__bar {\r
  background: var(--xs-color-accent);\r
}\r
.xs-progress--warning .xs-progress__bar {\r
  background: var(--xs-color-warning);\r
}\r
.xs-progress--danger .xs-progress__bar {\r
  background: var(--xs-color-danger);\r
}\r
\r
/* ---------- 标签页 / 步骤 / 分页 ---------- */\r
\r
.xs-tabs-row {\r
  display: flex;\r
  align-items: flex-end;\r
  justify-content: space-between;\r
  gap: var(--xs-spacing-12);\r
  border-bottom: 1px solid var(--xs-color-border-subtle);\r
  margin-bottom: var(--xs-spacing-20);\r
  flex-wrap: wrap;\r
}\r
\r
.xs-tabs {\r
  display: flex;\r
  align-items: center;\r
  gap: var(--xs-spacing-4);\r
  overflow-x: auto;\r
  scrollbar-width: none;\r
  max-width: 100%;\r
}\r
\r
.xs-tabs::-webkit-scrollbar {\r
  display: none;\r
}\r
\r
.xs-tab {\r
  display: inline-flex;\r
  align-items: center;\r
  gap: 6px;\r
  height: 44px;\r
  padding: 0 var(--xs-spacing-12);\r
  border: 0;\r
  border-bottom: 2px solid transparent;\r
  background: transparent;\r
  color: var(--xs-color-text-secondary);\r
  font-size: var(--xs-typography-scale-nav-item-font-size);\r
  font-weight: var(--xs-typography-scale-nav-item-font-weight);\r
  cursor: pointer;\r
  white-space: nowrap;\r
  border-radius: var(--xs-radius-md) var(--xs-radius-md) 0 0;\r
}\r
\r
.xs-tab:hover {\r
  color: var(--xs-color-text-primary);\r
  background: var(--xs-color-bg-subtle);\r
}\r
\r
.xs-tab--active {\r
  color: var(--xs-color-text-primary);\r
  font-weight: var(--xs-typography-weight-semibold);\r
  border-bottom-color: var(--xs-color-brand);\r
}\r
\r
.xs-tab__count {\r
  font-family: var(--xs-typography-family-mono);\r
  font-size: 11px;\r
  background: var(--xs-color-bg-subtle);\r
  color: var(--xs-color-text-secondary);\r
  border-radius: var(--xs-radius-pill);\r
  padding: 0 6px;\r
  line-height: 18px;\r
  min-width: 20px;\r
  text-align: center;\r
}\r
\r
.xs-tab--active .xs-tab__count {\r
  background: var(--xs-color-brand);\r
  color: var(--xs-color-text-inverse);\r
}\r
\r
.xs-tabs-row__right {\r
  display: flex;\r
  align-items: center;\r
  gap: var(--xs-spacing-8);\r
  padding-bottom: 8px;\r
}\r
\r
.xs-steps {\r
  display: flex;\r
  align-items: center;\r
  gap: var(--xs-spacing-8);\r
  flex-wrap: wrap;\r
}\r
\r
.xs-step {\r
  display: inline-flex;\r
  align-items: center;\r
  gap: 6px;\r
  color: var(--xs-color-text-tertiary);\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
  line-height: var(--xs-typography-scale-caption-line-height);\r
}\r
\r
.xs-step__num {\r
  width: 24px;\r
  height: 24px;\r
  border-radius: var(--xs-radius-pill);\r
  border: 1px solid var(--xs-color-border);\r
  display: inline-flex;\r
  align-items: center;\r
  justify-content: center;\r
  font-family: var(--xs-typography-family-mono);\r
  font-size: 11px;\r
  background: var(--xs-color-bg-page);\r
  color: var(--xs-color-text-secondary);\r
  flex: 0 0 auto;\r
}\r
\r
.xs-step--current {\r
  color: var(--xs-color-text-primary);\r
  font-weight: var(--xs-typography-weight-semibold);\r
}\r
\r
.xs-step--current .xs-step__num {\r
  border: 2px solid var(--xs-color-brand);\r
  color: var(--xs-color-text-primary);\r
}\r
\r
.xs-step--done {\r
  color: var(--xs-color-text-secondary);\r
}\r
\r
.xs-step--done .xs-step__num {\r
  background: var(--xs-color-brand);\r
  border-color: var(--xs-color-brand);\r
  color: var(--xs-color-text-inverse);\r
}\r
\r
.xs-step + .xs-step::before {\r
  content: '';\r
  width: 20px;\r
  height: 1px;\r
  background: var(--xs-color-border-subtle);\r
  margin-right: 2px;\r
  display: inline-block;\r
}\r
\r
.xs-pagination {\r
  display: flex;\r
  align-items: center;\r
  justify-content: space-between;\r
  gap: var(--xs-spacing-12);\r
  flex-wrap: wrap;\r
  padding: var(--xs-spacing-12) var(--xs-spacing-4) 0;\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
  color: var(--xs-color-text-secondary);\r
}\r
\r
.xs-pagination__controls {\r
  display: flex;\r
  align-items: center;\r
  gap: var(--xs-spacing-8);\r
  flex-wrap: wrap;\r
}\r
\r
.xs-pagination__size {\r
  display: inline-flex;\r
  align-items: center;\r
  gap: 6px;\r
}\r
\r
.xs-pagination__size .xs-select {\r
  width: auto;\r
  height: 32px;\r
  min-height: 32px;\r
  padding: 0 24px 0 8px;\r
  font-size: 12px;\r
}\r
\r
/* ---------- 表格 ---------- */\r
\r
.xs-table-wrap {\r
  width: 100%;\r
  overflow-x: auto;\r
  border: 1px solid var(--xs-color-border-subtle);\r
  border-radius: var(--xs-radius-lg);\r
  background: var(--xs-color-bg-page);\r
}\r
\r
.xs-table {\r
  width: 100%;\r
  border-collapse: collapse;\r
  font-size: var(--xs-typography-scale-body-font-size);\r
  text-align: left;\r
  min-width: 720px;\r
}\r
\r
.xs-table--compact {\r
  min-width: 0;\r
}\r
\r
.xs-table th {\r
  background: var(--xs-color-bg-subtle);\r
  color: var(--xs-color-text-secondary);\r
  font-size: var(--xs-typography-scale-table-header-font-size);\r
  line-height: var(--xs-typography-scale-table-header-line-height);\r
  font-weight: var(--xs-typography-scale-table-header-font-weight);\r
  text-align: left;\r
  padding: 10px var(--xs-spacing-16);\r
  white-space: nowrap;\r
  border-bottom: 1px solid var(--xs-color-border-subtle);\r
}\r
\r
.xs-table td {\r
  padding: 10px var(--xs-spacing-16);\r
  border-bottom: 1px solid var(--xs-color-border-subtle);\r
  vertical-align: middle;\r
  height: 48px;\r
  overflow-wrap: anywhere;\r
}\r
\r
.xs-table tbody tr:last-child td {\r
  border-bottom: 0;\r
}\r
\r
.xs-table tbody tr:hover td {\r
  background: var(--xs-color-bg-subtle);\r
}\r
\r
.xs-table tbody tr[aria-selected='true'] td {\r
  background: var(--xs-color-cobalt-soft);\r
}\r
\r
.xs-table__num {\r
  text-align: right !important;\r
  font-family: var(--xs-typography-family-mono);\r
  font-variant-numeric: tabular-nums;\r
  white-space: nowrap;\r
}\r
\r
.xs-table__cell--strong {\r
  font-weight: var(--xs-typography-weight-semibold);\r
  color: var(--xs-color-text-primary);\r
}\r
\r
.xs-table__row--clickable {\r
  cursor: pointer;\r
}\r
\r
.xs-table__row--clickable:focus-visible {\r
  outline: var(--xs-focus-ring-width) var(--xs-focus-ring-style) var(--xs-focus-ring-color);\r
  outline-offset: -2px;\r
}\r
\r
.xs-th-sort {\r
  display: inline-flex;\r
  align-items: center;\r
  gap: 4px;\r
  border: 0;\r
  background: transparent;\r
  color: inherit;\r
  font: inherit;\r
  cursor: pointer;\r
  padding: 0;\r
}\r
\r
.xs-th-sort:hover {\r
  color: var(--xs-color-text-primary);\r
}\r
\r
.xs-table-empty {\r
  padding: var(--xs-spacing-32) var(--xs-spacing-16);\r
  text-align: center;\r
  color: var(--xs-color-text-secondary);\r
}\r
\r
.xs-detail-list {\r
  display: grid;\r
  grid-template-columns: repeat(2, minmax(0, 1fr));\r
  gap: var(--xs-spacing-12) var(--xs-spacing-24);\r
  margin: 0;\r
}\r
\r
.xs-detail-list--cols-1 {\r
  grid-template-columns: 1fr;\r
}\r
.xs-detail-list--cols-3 {\r
  grid-template-columns: repeat(3, minmax(0, 1fr));\r
}\r
\r
.xs-detail-list__item {\r
  min-width: 0;\r
}\r
\r
.xs-detail-list__item--wide {\r
  grid-column: 1 / -1;\r
}\r
\r
.xs-detail-list dt {\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
  line-height: var(--xs-typography-scale-caption-line-height);\r
  color: var(--xs-color-text-secondary);\r
}\r
\r
.xs-detail-list dd {\r
  margin: 2px 0 0;\r
  overflow-wrap: anywhere;\r
  white-space: pre-wrap;\r
}\r
\r
/* ---------- 弹窗 / 抽屉 ---------- */\r
\r
.xs-overlay {\r
  position: fixed;\r
  inset: 0;\r
  z-index: var(--xs-z-index-dialog);\r
  background: var(--xs-color-overlay);\r
  display: flex;\r
  padding: var(--xs-spacing-24);\r
}\r
\r
.xs-overlay--dialog {\r
  align-items: flex-start;\r
  justify-content: center;\r
  overflow-y: auto;\r
  padding: 48px var(--xs-spacing-16);\r
}\r
\r
.xs-overlay--drawer {\r
  z-index: var(--xs-z-index-drawer);\r
  align-items: stretch;\r
  justify-content: flex-end;\r
  padding: 0;\r
}\r
\r
.xs-dialog {\r
  background: var(--xs-color-bg-page);\r
  border: 1px solid var(--xs-color-border-subtle);\r
  border-radius: var(--xs-radius-xl);\r
  box-shadow: var(--xs-shadow-raised);\r
  width: 100%;\r
  max-width: var(--xs-layout-dialog-width-wide);\r
  margin: auto;\r
  display: flex;\r
  flex-direction: column;\r
  max-height: calc(100vh - 96px);\r
  outline: none;\r
  text-align: left;\r
  animation: xs-dialog-in var(--xs-motion-duration-slow) var(--xs-motion-easing);\r
}\r
\r
.xs-dialog--confirm {\r
  max-width: var(--xs-layout-dialog-width-confirm);\r
}\r
\r
.xs-dialog--wide {\r
  max-width: var(--xs-layout-dialog-width-wide);\r
}\r
\r
.xs-dialog--wideMin {\r
  max-width: var(--xs-layout-dialog-width-wide-min);\r
}\r
\r
.xs-dialog--wideMax {\r
  max-width: var(--xs-layout-dialog-width-wide-max);\r
}\r
\r
@keyframes xs-dialog-in {\r
  from {\r
    opacity: 0;\r
    transform: translateY(6px);\r
  }\r
  to {\r
    opacity: 1;\r
    transform: translateY(0);\r
  }\r
}\r
\r
.xs-dialog__head {\r
  display: flex;\r
  align-items: flex-start;\r
  justify-content: space-between;\r
  gap: var(--xs-spacing-12);\r
  padding: var(--xs-spacing-20) var(--xs-spacing-24) var(--xs-spacing-12);\r
  flex: 0 0 auto;\r
}\r
\r
.xs-dialog__heading {\r
  display: flex;\r
  align-items: flex-start;\r
  gap: var(--xs-spacing-12);\r
  min-width: 0;\r
}\r
\r
.xs-dialog__icon {\r
  width: 36px;\r
  height: 36px;\r
  border-radius: var(--xs-radius-md);\r
  background: var(--xs-color-bg-subtle);\r
  color: var(--xs-color-text-primary);\r
  display: inline-flex;\r
  align-items: center;\r
  justify-content: center;\r
  flex: 0 0 auto;\r
}\r
\r
.xs-dialog__title {\r
  font-size: var(--xs-typography-scale-dialog-title-font-size);\r
  line-height: var(--xs-typography-scale-dialog-title-line-height);\r
  font-weight: var(--xs-typography-scale-dialog-title-font-weight);\r
  overflow-wrap: anywhere;\r
}\r
\r
.xs-dialog__subtitle {\r
  color: var(--xs-color-text-secondary);\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
  line-height: var(--xs-typography-scale-caption-line-height);\r
  margin-top: 2px;\r
}\r
\r
.xs-dialog__body {\r
  padding: var(--xs-spacing-8) var(--xs-spacing-24) var(--xs-spacing-20);\r
  overflow-y: auto;\r
  flex: 1 1 auto;\r
  min-height: 0;\r
}\r
\r
.xs-dialog__footer {\r
  display: flex;\r
  align-items: center;\r
  justify-content: flex-end;\r
  gap: var(--xs-spacing-8);\r
  padding: var(--xs-spacing-12) var(--xs-spacing-24);\r
  border-top: 1px solid var(--xs-color-border-subtle);\r
  flex-wrap: wrap;\r
  flex: 0 0 auto;\r
  background: var(--xs-color-bg-page);\r
  border-radius: 0 0 var(--xs-radius-xl) var(--xs-radius-xl);\r
}\r
\r
.xs-drawer {\r
  position: relative;\r
  background: var(--xs-color-bg-page);\r
  width: var(--xs-layout-drawer-width-default);\r
  max-width: calc(100vw - 32px);\r
  height: 100vh;\r
  height: 100dvh;\r
  display: flex;\r
  flex-direction: column;\r
  box-shadow: var(--xs-shadow-raised);\r
  border-left: 1px solid var(--xs-color-border-subtle);\r
  animation: xs-drawer-in var(--xs-motion-duration-drawer) var(--xs-motion-easing);\r
  outline: none;\r
  text-align: left;\r
}\r
\r
.xs-drawer--sm {\r
  width: var(--xs-layout-drawer-width-min);\r
}\r
.xs-drawer--md {\r
  width: 440px;\r
}\r
.xs-drawer--lg {\r
  width: var(--xs-layout-drawer-width-max);\r
}\r
\r
@keyframes xs-drawer-in {\r
  from {\r
    transform: translateX(16px);\r
    opacity: 0;\r
  }\r
  to {\r
    transform: translateX(0);\r
    opacity: 1;\r
  }\r
}\r
\r
.xs-drawer__head {\r
  display: flex;\r
  align-items: flex-start;\r
  justify-content: space-between;\r
  gap: var(--xs-spacing-8);\r
  padding: var(--xs-spacing-16) var(--xs-spacing-20);\r
  border-bottom: 1px solid var(--xs-color-border-subtle);\r
  flex: 0 0 auto;\r
}\r
\r
.xs-drawer__heading {\r
  display: flex;\r
  align-items: flex-start;\r
  gap: var(--xs-spacing-8);\r
  min-width: 0;\r
}\r
\r
.xs-drawer__icon {\r
  width: 30px;\r
  height: 30px;\r
  border-radius: var(--xs-radius-md);\r
  background: var(--xs-color-bg-subtle);\r
  display: inline-flex;\r
  align-items: center;\r
  justify-content: center;\r
  flex: 0 0 auto;\r
}\r
\r
.xs-drawer__title {\r
  font-size: var(--xs-typography-scale-drawer-title-font-size);\r
  line-height: var(--xs-typography-scale-drawer-title-line-height);\r
  font-weight: var(--xs-typography-scale-drawer-title-font-weight);\r
  overflow-wrap: anywhere;\r
}\r
\r
.xs-drawer__subtitle {\r
  color: var(--xs-color-text-secondary);\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
  line-height: var(--xs-typography-scale-caption-line-height);\r
  margin-top: 2px;\r
  overflow-wrap: anywhere;\r
}\r
\r
.xs-drawer__body {\r
  padding: var(--xs-spacing-16) var(--xs-spacing-20) var(--xs-spacing-24);\r
  overflow-y: auto;\r
  flex: 1 1 auto;\r
  min-height: 0;\r
}\r
\r
.xs-drawer__footer {\r
  display: flex;\r
  align-items: center;\r
  justify-content: flex-end;\r
  gap: var(--xs-spacing-8);\r
  padding: var(--xs-spacing-12) var(--xs-spacing-20);\r
  border-top: 1px solid var(--xs-color-border-subtle);\r
  flex-wrap: wrap;\r
  flex: 0 0 auto;\r
  background: var(--xs-color-bg-page);\r
}\r
\r
.xs-guard {\r
  padding: var(--xs-spacing-24);\r
  text-align: center;\r
}\r
\r
.xs-guard__icon {\r
  width: 44px;\r
  height: 44px;\r
  border-radius: var(--xs-radius-pill);\r
  background: var(--xs-color-warning-soft);\r
  color: var(--xs-color-warning);\r
  display: inline-flex;\r
  align-items: center;\r
  justify-content: center;\r
  margin-bottom: var(--xs-spacing-12);\r
}\r
\r
.xs-guard__title {\r
  font-size: var(--xs-typography-scale-section-title-font-size);\r
  line-height: var(--xs-typography-scale-section-title-line-height);\r
  font-weight: var(--xs-typography-scale-section-title-font-weight);\r
}\r
\r
.xs-guard__desc {\r
  color: var(--xs-color-text-secondary);\r
  margin: var(--xs-spacing-8) auto var(--xs-spacing-20);\r
  max-width: 40ch;\r
}\r
\r
.xs-guard__actions {\r
  display: flex;\r
  align-items: center;\r
  justify-content: center;\r
  gap: var(--xs-spacing-8);\r
  flex-wrap: wrap;\r
}\r
\r
.xs-confirm__msg {\r
  color: var(--xs-color-text-secondary);\r
  margin-bottom: var(--xs-spacing-12);\r
  overflow-wrap: anywhere;\r
}\r
\r
/* 遮罩层内针对表单元素 */\r
.xs-overlay .xs-field {\r
  margin-bottom: var(--xs-spacing-12);\r
}\r
\r
/* ---------- 下拉菜单 ---------- */\r
\r
.xs-menu-wrap {\r
  position: relative;\r
  display: inline-flex;\r
}\r
\r
.xs-menu {\r
  position: absolute;\r
  top: calc(100% + 6px);\r
  right: 0;\r
  z-index: var(--xs-z-index-dialog);\r
  min-width: 190px;\r
  max-width: min(300px, calc(100vw - 24px));\r
  background: var(--xs-color-bg-page);\r
  border: 1px solid var(--xs-color-border-subtle);\r
  border-radius: var(--xs-radius-lg);\r
  box-shadow: var(--xs-shadow-raised);\r
  padding: var(--xs-spacing-4);\r
  text-align: left;\r
}\r
\r
.xs-menu--left {\r
  right: auto;\r
  left: 0;\r
}\r
\r
.xs-menu__item {\r
  display: flex;\r
  align-items: center;\r
  gap: var(--xs-spacing-8);\r
  width: 100%;\r
  min-height: 44px;\r
  padding: var(--xs-spacing-8) var(--xs-spacing-12);\r
  border: 0;\r
  border-radius: var(--xs-radius-md);\r
  background: transparent;\r
  color: var(--xs-color-text-primary);\r
  text-align: left;\r
  cursor: pointer;\r
  font-size: var(--xs-typography-scale-body-font-size);\r
}\r
\r
.xs-menu__item:hover {\r
  background: var(--xs-color-bg-subtle);\r
}\r
\r
.xs-menu__item:disabled {\r
  color: var(--xs-color-text-tertiary);\r
  cursor: not-allowed;\r
}\r
\r
.xs-menu__item--danger {\r
  color: var(--xs-color-danger);\r
}\r
\r
.xs-menu__item--danger:hover {\r
  background: var(--xs-color-danger-soft);\r
}\r
\r
.xs-menu__text {\r
  display: flex;\r
  flex-direction: column;\r
  gap: 1px;\r
  min-width: 0;\r
}\r
\r
.xs-menu__hint {\r
  font-size: 11px;\r
  color: var(--xs-color-text-tertiary);\r
  line-height: 15px;\r
}\r
\r
.xs-menu__divider {\r
  height: 1px;\r
  background: var(--xs-color-border-subtle);\r
  margin: var(--xs-spacing-4) 0;\r
}\r
\r
.xs-copy {\r
  display: inline-flex;\r
  align-items: center;\r
  justify-content: center;\r
  width: 24px;\r
  height: 24px;\r
  border: 0;\r
  border-radius: var(--xs-radius-sm);\r
  background: transparent;\r
  color: var(--xs-color-text-secondary);\r
  cursor: pointer;\r
  vertical-align: middle;\r
}\r
\r
.xs-copy:hover {\r
  background: var(--xs-color-bg-subtle);\r
  color: var(--xs-color-text-primary);\r
}\r
\r
/* ---------- Toast ---------- */\r
\r
.xs-toaster {\r
  position: fixed;\r
  top: calc(var(--xs-layout-top-nav-height) + 12px);\r
  right: var(--xs-spacing-16);\r
  z-index: var(--xs-z-index-toast);\r
  display: flex;\r
  flex-direction: column;\r
  gap: var(--xs-spacing-8);\r
  width: min(420px, calc(100vw - 32px));\r
  pointer-events: none;\r
}\r
\r
.xs-toast {\r
  pointer-events: auto;\r
  display: flex;\r
  align-items: flex-start;\r
  gap: var(--xs-spacing-8);\r
  padding: var(--xs-spacing-12);\r
  border-radius: var(--xs-radius-lg);\r
  border: 1px solid var(--xs-color-border-subtle);\r
  border-left: 3px solid var(--xs-color-info);\r
  background: var(--xs-color-bg-page);\r
  box-shadow: var(--xs-shadow-raised);\r
  animation: xs-toast-in var(--xs-motion-duration-base) var(--xs-motion-easing);\r
}\r
\r
@keyframes xs-toast-in {\r
  from {\r
    opacity: 0;\r
    transform: translateY(-4px);\r
  }\r
  to {\r
    opacity: 1;\r
    transform: translateY(0);\r
  }\r
}\r
\r
.xs-toast__icon {\r
  flex: 0 0 auto;\r
  margin-top: 2px;\r
}\r
\r
.xs-toast--success {\r
  border-left-color: var(--xs-color-success);\r
}\r
.xs-toast--success .xs-toast__icon {\r
  color: var(--xs-color-success);\r
}\r
.xs-toast--error {\r
  border-left-color: var(--xs-color-danger);\r
}\r
.xs-toast--error .xs-toast__icon {\r
  color: var(--xs-color-danger);\r
}\r
.xs-toast--warning {\r
  border-left-color: var(--xs-color-warning);\r
}\r
.xs-toast--warning .xs-toast__icon {\r
  color: var(--xs-color-warning);\r
}\r
.xs-toast--info .xs-toast__icon {\r
  color: var(--xs-color-info);\r
}\r
\r
.xs-toast__body {\r
  flex: 1 1 auto;\r
  min-width: 0;\r
}\r
\r
.xs-toast__msg {\r
  font-size: var(--xs-typography-scale-body-font-size);\r
  overflow-wrap: anywhere;\r
}\r
\r
.xs-toast__detail {\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
  color: var(--xs-color-text-secondary);\r
  margin-top: 2px;\r
  overflow-wrap: anywhere;\r
}\r
\r
/* ---------- 报告 iframe ---------- */\r
\r
.xs-report-frame {\r
  border: 1px solid var(--xs-color-border-subtle);\r
  border-radius: var(--xs-radius-lg);\r
  overflow: hidden;\r
  background: var(--xs-color-bg-page);\r
}\r
\r
.xs-report-frame__bar {\r
  display: flex;\r
  align-items: center;\r
  justify-content: space-between;\r
  gap: var(--xs-spacing-8);\r
  padding: var(--xs-spacing-8) var(--xs-spacing-12);\r
  background: var(--xs-color-bg-subtle);\r
  border-bottom: 1px solid var(--xs-color-border-subtle);\r
  flex-wrap: wrap;\r
}\r
\r
.xs-report-frame__status {\r
  display: inline-flex;\r
  align-items: center;\r
  gap: 6px;\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
  color: var(--xs-color-text-secondary);\r
}\r
\r
.xs-report-frame__actions {\r
  display: flex;\r
  align-items: center;\r
  gap: var(--xs-spacing-4);\r
  flex-wrap: wrap;\r
}\r
\r
.xs-report-frame__iframe {\r
  display: block;\r
  width: 100%;\r
  border: 0;\r
  background: var(--xs-color-bg-subtle);\r
}\r
\r
.xs-report-frame__iframe.is-hidden {\r
  display: none;\r
}\r
\r
.xs-report-frame__frame-body {\r
  position: relative;\r
}\r
\r
.xs-report-frame__note {\r
  padding: var(--xs-spacing-8) var(--xs-spacing-12);\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
  color: var(--xs-color-text-secondary);\r
  border-top: 1px solid var(--xs-color-border-subtle);\r
}\r
\r
.xs-report-frame__fallback {\r
  padding: var(--xs-spacing-16);\r
}\r
\r
.xs-report-frame--empty {\r
  padding: var(--xs-spacing-16);\r
}\r
\r
/* ---------- 通用列表 / 卡片行 ---------- */\r
\r
.xs-list {\r
  display: flex;\r
  flex-direction: column;\r
}\r
\r
.xs-list__item {\r
  display: flex;\r
  align-items: flex-start;\r
  gap: var(--xs-spacing-12);\r
  padding: var(--xs-spacing-12) 0;\r
  border-bottom: 1px solid var(--xs-color-border-subtle);\r
}\r
\r
.xs-list__item:last-child {\r
  border-bottom: 0;\r
}\r
\r
.xs-list__item--clickable {\r
  cursor: pointer;\r
  border-radius: var(--xs-radius-md);\r
  padding-left: var(--xs-spacing-8);\r
  padding-right: var(--xs-spacing-8);\r
  border-bottom: 0;\r
}\r
\r
.xs-list__item--clickable:hover {\r
  background: var(--xs-color-bg-subtle);\r
}\r
\r
.xs-list__main {\r
  flex: 1 1 auto;\r
  min-width: 0;\r
}\r
\r
.xs-list__title {\r
  font-weight: var(--xs-typography-weight-semibold);\r
  overflow-wrap: anywhere;\r
}\r
\r
.xs-list__title a {\r
  color: var(--xs-color-text-primary);\r
}\r
\r
.xs-list__title a:hover {\r
  color: var(--xs-color-info);\r
}\r
\r
.xs-list__meta {\r
  color: var(--xs-color-text-secondary);\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
  line-height: var(--xs-typography-scale-caption-line-height);\r
  margin-top: 2px;\r
  display: flex;\r
  align-items: center;\r
  gap: var(--xs-spacing-8);\r
  flex-wrap: wrap;\r
}\r
\r
.xs-list__side {\r
  flex: 0 0 auto;\r
  display: flex;\r
  align-items: center;\r
  gap: var(--xs-spacing-8);\r
}\r
\r
/* ---------- 首页 ---------- */\r
\r
.xs-home-hero {\r
  display: flex;\r
  align-items: flex-end;\r
  justify-content: space-between;\r
  gap: var(--xs-spacing-16);\r
  margin-bottom: var(--xs-spacing-20);\r
  flex-wrap: wrap;\r
}\r
\r
.xs-home-hero__title {\r
  font-size: var(--xs-typography-scale-h1-font-size);\r
  line-height: var(--xs-typography-scale-h1-line-height);\r
  font-weight: 700;\r
  letter-spacing: var(--xs-typography-letter-spacing-tight);\r
}\r
\r
.xs-home-hero__meta {\r
  display: flex;\r
  align-items: center;\r
  gap: var(--xs-spacing-8);\r
  flex-wrap: wrap;\r
  color: var(--xs-color-text-secondary);\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
  margin-top: var(--xs-spacing-4);\r
}\r
\r
.xs-home-hero__meta .xs-dot::before {\r
  content: '·';\r
  margin-right: var(--xs-spacing-8);\r
  color: var(--xs-color-text-tertiary);\r
}\r
\r
.xs-quick-actions {\r
  display: flex;\r
  align-items: center;\r
  gap: var(--xs-spacing-8);\r
  flex-wrap: wrap;\r
  margin-bottom: var(--xs-spacing-24);\r
}\r
\r
.xs-kpi-grid {\r
  display: grid;\r
  grid-template-columns: repeat(3, minmax(0, 1fr));\r
  gap: var(--xs-spacing-16);\r
  margin-bottom: var(--xs-spacing-24);\r
}\r
\r
.xs-kpi {\r
  display: flex;\r
  flex-direction: column;\r
  gap: var(--xs-spacing-8);\r
  text-align: left;\r
  border: 1px solid var(--xs-color-border-subtle);\r
  border-radius: var(--xs-radius-xl);\r
  background: var(--xs-color-bg-page);\r
  padding: var(--xs-spacing-20);\r
  box-shadow: var(--xs-shadow-card);\r
  min-width: 0;\r
  transition: border-color var(--xs-motion-duration-fast) var(--xs-motion-easing), box-shadow var(--xs-motion-duration-fast) var(--xs-motion-easing), transform var(--xs-motion-duration-fast) var(--xs-motion-easing);\r
  color: var(--xs-color-text-primary);\r
  font: inherit;\r
  width: 100%;\r
}\r
\r
button.xs-kpi,\r
a.xs-kpi {\r
  cursor: pointer;\r
}\r
\r
button.xs-kpi:hover,\r
a.xs-kpi:hover {\r
  border-color: var(--xs-color-border);\r
  box-shadow: var(--xs-shadow-raised);\r
  text-decoration: none;\r
}\r
\r
.xs-kpi__top {\r
  display: flex;\r
  align-items: center;\r
  justify-content: space-between;\r
  gap: var(--xs-spacing-8);\r
}\r
\r
.xs-kpi__label {\r
  font-size: var(--xs-typography-scale-kpi-label-font-size);\r
  line-height: var(--xs-typography-scale-kpi-label-line-height);\r
  font-weight: var(--xs-typography-scale-kpi-label-font-weight);\r
  color: var(--xs-color-text-secondary);\r
}\r
\r
.xs-kpi__icon {\r
  width: 32px;\r
  height: 32px;\r
  border-radius: var(--xs-radius-md);\r
  background: var(--xs-color-bg-subtle);\r
  display: inline-flex;\r
  align-items: center;\r
  justify-content: center;\r
  color: var(--xs-color-text-secondary);\r
  flex: 0 0 auto;\r
}\r
\r
.xs-kpi__value {\r
  font-family: var(--xs-typography-scale-kpi-value-font-family);\r
  font-size: var(--xs-typography-scale-kpi-value-font-size);\r
  line-height: var(--xs-typography-scale-kpi-value-line-height);\r
  font-weight: var(--xs-typography-scale-kpi-value-font-weight);\r
  font-variant-numeric: tabular-nums;\r
  letter-spacing: var(--xs-typography-letter-spacing-tight);\r
  display: flex;\r
  align-items: baseline;\r
  gap: 6px;\r
}\r
\r
.xs-kpi__unit {\r
  font-family: var(--xs-typography-family-sans);\r
  font-size: 12px;\r
  font-weight: var(--xs-typography-weight-regular);\r
  color: var(--xs-color-text-secondary);\r
  letter-spacing: 0;\r
}\r
\r
.xs-kpi__sub {\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
  line-height: var(--xs-typography-scale-caption-line-height);\r
  color: var(--xs-color-text-secondary);\r
  min-height: 18px;\r
}\r
\r
.xs-kpi__more {\r
  font-size: 11px;\r
  line-height: 16px;\r
  color: var(--xs-color-text-tertiary);\r
  margin-top: 2px;\r
}\r
\r
.xs-kpi__more summary {\r
  cursor: pointer;\r
  color: var(--xs-color-text-secondary);\r
  list-style: none;\r
  display: inline-flex;\r
  align-items: center;\r
  gap: 4px;\r
}\r
\r
.xs-kpi__more summary::-webkit-details-marker {\r
  display: none;\r
}\r
\r
.xs-kpi__more summary::after {\r
  content: '+';\r
  font-family: var(--xs-typography-family-mono);\r
}\r
\r
.xs-kpi__more[open] summary::after {\r
  content: '−';\r
}\r
\r
.xs-kpi__more-body {\r
  margin-top: 4px;\r
  color: var(--xs-color-text-secondary);\r
  overflow-wrap: anywhere;\r
}\r
\r
.xs-kpi__error {\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
  color: var(--xs-color-danger);\r
}\r
\r
.xs-home-grid {\r
  display: grid;\r
  grid-template-columns: minmax(0, 1.45fr) minmax(0, 1fr);\r
  gap: var(--xs-spacing-24);\r
  align-items: start;\r
}\r
\r
.xs-home-grid > * {\r
  min-width: 0;\r
}\r
\r
.xs-requirement-progress {\r
  display: flex;\r
  flex-direction: column;\r
  gap: var(--xs-spacing-12);\r
}\r
\r
.xs-req-row {\r
  display: flex;\r
  align-items: flex-start;\r
  gap: var(--xs-spacing-12);\r
  padding: var(--xs-spacing-12);\r
  margin: 0 calc(var(--xs-spacing-8) * -1);\r
  border-radius: var(--xs-radius-md);\r
  transition: background-color var(--xs-motion-duration-fast) var(--xs-motion-easing);\r
}\r
\r
.xs-req-row:hover {\r
  background: var(--xs-color-bg-subtle);\r
}\r
\r
.xs-req-row__main {\r
  flex: 1 1 auto;\r
  min-width: 0;\r
}\r
\r
.xs-req-row__title {\r
  font-weight: var(--xs-typography-weight-semibold);\r
  overflow-wrap: anywhere;\r
}\r
\r
.xs-req-row__title a {\r
  color: var(--xs-color-text-primary);\r
}\r
\r
.xs-req-row__meta {\r
  color: var(--xs-color-text-secondary);\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
  margin-top: 2px;\r
  display: flex;\r
  align-items: center;\r
  gap: var(--xs-spacing-8);\r
  flex-wrap: wrap;\r
}\r
\r
.xs-req-row__progress {\r
  margin-top: var(--xs-spacing-8);\r
  max-width: 420px;\r
}\r
\r
.xs-req-row__side {\r
  flex: 0 0 auto;\r
  display: flex;\r
  flex-direction: column;\r
  align-items: flex-end;\r
  gap: 6px;\r
}\r
\r
/* ---------- 数据助手 ---------- */\r
\r
.xs-assistant {\r
  display: flex;\r
  flex-direction: column;\r
  gap: var(--xs-spacing-12);\r
  min-width: 0;\r
}\r
\r
.xs-assistant__chips {\r
  display: flex;\r
  gap: 6px;\r
  flex-wrap: wrap;\r
}\r
\r
.xs-chip {\r
  display: inline-flex;\r
  align-items: center;\r
  gap: 4px;\r
  min-height: 30px;\r
  padding: 4px 10px;\r
  border: 1px solid var(--xs-color-border-subtle);\r
  border-radius: var(--xs-radius-pill);\r
  background: var(--xs-color-bg-page);\r
  color: var(--xs-color-text-secondary);\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
  cursor: pointer;\r
  text-align: left;\r
}\r
\r
.xs-chip:hover {\r
  background: var(--xs-color-bg-subtle);\r
  color: var(--xs-color-text-primary);\r
  border-color: var(--xs-color-border);\r
}\r
\r
.xs-assistant__form {\r
  display: flex;\r
  flex-direction: column;\r
  gap: var(--xs-spacing-8);\r
}\r
\r
.xs-assistant__input-row {\r
  display: flex;\r
  align-items: flex-end;\r
  gap: var(--xs-spacing-8);\r
}\r
\r
.xs-assistant__input-row .xs-textarea {\r
  flex: 1 1 auto;\r
  min-height: 64px;\r
}\r
\r
.xs-assistant__result {\r
  border: 1px solid var(--xs-color-border-subtle);\r
  border-radius: var(--xs-radius-lg);\r
  padding: var(--xs-spacing-16);\r
  background: var(--xs-color-bg-page);\r
  display: flex;\r
  flex-direction: column;\r
  gap: var(--xs-spacing-12);\r
  min-width: 0;\r
}\r
\r
.xs-assistant__result-head {\r
  display: flex;\r
  align-items: center;\r
  gap: var(--xs-spacing-8);\r
  flex-wrap: wrap;\r
}\r
\r
.xs-assistant__answer {\r
  font-size: var(--xs-typography-scale-body-font-size);\r
  line-height: 1.65;\r
  overflow-wrap: anywhere;\r
  white-space: pre-wrap;\r
}\r
\r
.xs-assistant__defs {\r
  display: flex;\r
  flex-direction: column;\r
  gap: 4px;\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
  color: var(--xs-color-text-secondary);\r
}\r
\r
.xs-assistant__table {\r
  margin-top: 2px;\r
}\r
\r
.xs-assistant__links {\r
  display: flex;\r
  gap: var(--xs-spacing-8);\r
  flex-wrap: wrap;\r
}\r
\r
.xs-assistant__foot {\r
  display: flex;\r
  align-items: center;\r
  gap: var(--xs-spacing-8);\r
  flex-wrap: wrap;\r
  font-size: 11px;\r
  color: var(--xs-color-text-tertiary);\r
  font-family: var(--xs-typography-family-mono);\r
}\r
\r
/* ---------- 助手侧栏 / 分栏 ---------- */\r
\r
.xs-split {\r
  display: grid;\r
  grid-template-columns: minmax(0, 1fr);\r
  gap: var(--xs-spacing-24);\r
  align-items: start;\r
}\r
\r
@media (min-width: 1280px) {\r
  .xs-split--with-aside {\r
    grid-template-columns: minmax(0, 1fr) var(--xs-layout-assistant-width);\r
  }\r
}\r
\r
.xs-aside {\r
  border: 1px solid var(--xs-color-border-subtle);\r
  border-radius: var(--xs-radius-xl);\r
  background: var(--xs-color-bg-page);\r
  padding: var(--xs-spacing-16);\r
  box-shadow: var(--xs-shadow-card);\r
  min-width: 0;\r
  position: sticky;\r
  top: calc(var(--xs-layout-top-nav-height) + 16px);\r
}\r
\r
.xs-aside__head {\r
  display: flex;\r
  align-items: flex-start;\r
  justify-content: space-between;\r
  gap: var(--xs-spacing-8);\r
  margin-bottom: var(--xs-spacing-12);\r
}\r
\r
.xs-aside__title {\r
  font-size: var(--xs-typography-scale-card-title-font-size);\r
  line-height: var(--xs-typography-scale-card-title-line-height);\r
  font-weight: var(--xs-typography-scale-card-title-font-weight);\r
  display: flex;\r
  align-items: center;\r
  gap: 6px;\r
}\r
\r
.xs-aside__desc {\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
  color: var(--xs-color-text-secondary);\r
  line-height: var(--xs-typography-scale-caption-line-height);\r
  margin-top: 2px;\r
}\r
\r
/* ---------- 筛选栏 ---------- */\r
\r
.xs-filterbar {\r
  display: flex;\r
  align-items: flex-end;\r
  gap: var(--xs-spacing-8);\r
  flex-wrap: wrap;\r
  margin-bottom: var(--xs-spacing-16);\r
  padding: var(--xs-spacing-12);\r
  border: 1px solid var(--xs-color-border-subtle);\r
  border-radius: var(--xs-radius-lg);\r
  background: var(--xs-color-bg-subtle);\r
}\r
\r
.xs-filterbar__item {\r
  display: flex;\r
  flex-direction: column;\r
  gap: 4px;\r
  min-width: 140px;\r
  flex: 0 1 auto;\r
}\r
\r
.xs-filterbar__item--grow {\r
  flex: 1 1 200px;\r
}\r
\r
.xs-filterbar__item > label,\r
.xs-filterbar__label {\r
  font-size: 11px;\r
  line-height: 16px;\r
  font-weight: var(--xs-typography-weight-medium);\r
  color: var(--xs-color-text-secondary);\r
}\r
\r
.xs-filterbar .xs-input,\r
.xs-filterbar .xs-select {\r
  height: 36px;\r
  min-height: 36px;\r
  background: var(--xs-color-bg-page);\r
}\r
\r
.xs-filterbar__actions {\r
  display: flex;\r
  align-items: center;\r
  gap: var(--xs-spacing-4);\r
  margin-left: auto;\r
  flex-wrap: wrap;\r
}\r
\r
.xs-filterbar__row {\r
  display: flex;\r
  align-items: center;\r
  gap: var(--xs-spacing-16);\r
  flex-wrap: wrap;\r
  margin-bottom: var(--xs-spacing-12);\r
}\r
\r
.xs-filter-pills {\r
  display: flex;\r
  align-items: center;\r
  gap: 6px;\r
  flex-wrap: wrap;\r
}\r
\r
.xs-filter-count {\r
  color: var(--xs-color-text-secondary);\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
}\r
\r
/* ---------- 详情布局 ---------- */\r
\r
.xs-detail-grid {\r
  display: grid;\r
  grid-template-columns: minmax(0, 1fr);\r
  gap: var(--xs-spacing-24);\r
  align-items: start;\r
}\r
\r
@media (min-width: 1100px) {\r
  .xs-detail-grid--2 {\r
    grid-template-columns: minmax(0, 1.6fr) minmax(0, 1fr);\r
  }\r
}\r
\r
.xs-timeline {\r
  display: flex;\r
  flex-direction: column;\r
  gap: 0;\r
  margin: 0;\r
  padding: 0;\r
  list-style: none;\r
}\r
\r
.xs-timeline__item {\r
  position: relative;\r
  padding: 0 0 var(--xs-spacing-16) var(--xs-spacing-20);\r
  border-left: 2px solid var(--xs-color-border-subtle);\r
  margin-left: 5px;\r
}\r
\r
.xs-timeline__item:last-child {\r
  border-left-color: transparent;\r
  padding-bottom: 0;\r
}\r
\r
.xs-timeline__item::before {\r
  content: '';\r
  position: absolute;\r
  left: -6px;\r
  top: 4px;\r
  width: 10px;\r
  height: 10px;\r
  border-radius: var(--xs-radius-pill);\r
  background: var(--xs-color-bg-page);\r
  border: 2px solid var(--xs-color-border);\r
}\r
\r
.xs-timeline__item--active::before {\r
  border-color: var(--xs-color-cobalt);\r
  background: var(--xs-color-cobalt);\r
}\r
\r
.xs-timeline__item--overdue::before {\r
  border-color: var(--xs-color-danger);\r
  background: var(--xs-color-danger);\r
}\r
\r
.xs-timeline__head {\r
  display: flex;\r
  align-items: flex-start;\r
  justify-content: space-between;\r
  gap: var(--xs-spacing-8);\r
  flex-wrap: wrap;\r
}\r
\r
.xs-timeline__title {\r
  font-weight: var(--xs-typography-weight-semibold);\r
  font-size: var(--xs-typography-scale-label-font-size);\r
}\r
\r
.xs-timeline__time {\r
  font-size: 11px;\r
  color: var(--xs-color-text-tertiary);\r
  font-family: var(--xs-typography-family-mono);\r
  white-space: nowrap;\r
}\r
\r
.xs-timeline__body {\r
  color: var(--xs-color-text-secondary);\r
  font-size: var(--xs-typography-scale-body-font-size);\r
  overflow-wrap: anywhere;\r
  white-space: pre-wrap;\r
  margin-top: 2px;\r
}\r
\r
.xs-timeline__meta {\r
  color: var(--xs-color-text-secondary);\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
  margin-top: 4px;\r
  display: flex;\r
  align-items: center;\r
  gap: var(--xs-spacing-8);\r
  flex-wrap: wrap;\r
}\r
\r
/* 文件/附件 */\r
.xs-files {\r
  display: flex;\r
  flex-direction: column;\r
  gap: var(--xs-spacing-8);\r
}\r
\r
.xs-file {\r
  display: flex;\r
  align-items: center;\r
  gap: var(--xs-spacing-8);\r
  padding: var(--xs-spacing-8) var(--xs-spacing-12);\r
  border: 1px solid var(--xs-color-border-subtle);\r
  border-radius: var(--xs-radius-md);\r
  background: var(--xs-color-bg-page);\r
  min-width: 0;\r
}\r
\r
.xs-file__thumb {\r
  width: 40px;\r
  height: 40px;\r
  border-radius: var(--xs-radius-sm);\r
  object-fit: cover;\r
  background: var(--xs-color-bg-subtle);\r
  flex: 0 0 auto;\r
}\r
\r
.xs-file__icon {\r
  width: 36px;\r
  height: 36px;\r
  border-radius: var(--xs-radius-sm);\r
  background: var(--xs-color-bg-subtle);\r
  color: var(--xs-color-text-secondary);\r
  display: inline-flex;\r
  align-items: center;\r
  justify-content: center;\r
  flex: 0 0 auto;\r
}\r
\r
.xs-file__main {\r
  flex: 1 1 auto;\r
  min-width: 0;\r
}\r
\r
.xs-file__name {\r
  font-size: var(--xs-typography-scale-label-font-size);\r
  font-weight: var(--xs-typography-weight-medium);\r
  overflow: hidden;\r
  text-overflow: ellipsis;\r
  white-space: nowrap;\r
}\r
\r
.xs-file__meta {\r
  font-size: 11px;\r
  color: var(--xs-color-text-secondary);\r
  display: flex;\r
  align-items: center;\r
  gap: 6px;\r
  flex-wrap: wrap;\r
}\r
\r
.xs-dropzone {\r
  display: flex;\r
  flex-direction: column;\r
  align-items: center;\r
  justify-content: center;\r
  gap: 6px;\r
  text-align: center;\r
  padding: var(--xs-spacing-20);\r
  border: 1.5px dashed var(--xs-color-border);\r
  border-radius: var(--xs-radius-lg);\r
  background: var(--xs-color-bg-subtle);\r
  color: var(--xs-color-text-secondary);\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
  transition: border-color var(--xs-motion-duration-fast) var(--xs-motion-easing), background-color var(--xs-motion-duration-fast) var(--xs-motion-easing);\r
  cursor: pointer;\r
}\r
\r
.xs-dropzone:hover,\r
.xs-dropzone.is-drag {\r
  border-color: var(--xs-color-cobalt);\r
  background: var(--xs-color-cobalt-soft);\r
  color: var(--xs-color-info);\r
}\r
\r
.xs-dropzone__title {\r
  font-size: var(--xs-typography-scale-label-font-size);\r
  font-weight: var(--xs-typography-weight-medium);\r
  color: var(--xs-color-text-primary);\r
}\r
\r
.xs-dropzone__hint {\r
  color: var(--xs-color-text-secondary);\r
}\r
\r
.xs-dropzone input[type='file'] {\r
  position: absolute;\r
  width: 1px;\r
  height: 1px;\r
  opacity: 0;\r
  overflow: hidden;\r
}\r
\r
.xs-dropzone__btn {\r
  color: var(--xs-color-info);\r
  text-decoration: underline;\r
  text-underline-offset: 2px;\r
}\r
\r
/* 候选卡 / 方案详情 */\r
.xs-candidate {\r
  border: 1px solid var(--xs-color-border-subtle);\r
  border-radius: var(--xs-radius-lg);\r
  padding: var(--xs-spacing-20);\r
  background: var(--xs-color-bg-page);\r
  box-shadow: var(--xs-shadow-card);\r
  display: flex;\r
  flex-direction: column;\r
  gap: var(--xs-spacing-12);\r
  min-width: 0;\r
}\r
\r
.xs-candidate--selected {\r
  border: 2px solid var(--xs-color-brand);\r
}\r
\r
.xs-candidate__head {\r
  display: flex;\r
  align-items: flex-start;\r
  justify-content: space-between;\r
  gap: var(--xs-spacing-12);\r
  flex-wrap: wrap;\r
}\r
\r
.xs-candidate__rank {\r
  display: inline-flex;\r
  align-items: center;\r
  gap: 6px;\r
  flex-wrap: wrap;\r
  margin-bottom: 4px;\r
}\r
\r
.xs-candidate__title {\r
  font-size: var(--xs-typography-scale-card-title-font-size);\r
  line-height: var(--xs-typography-scale-card-title-line-height);\r
  font-weight: var(--xs-typography-scale-card-title-font-weight);\r
  overflow-wrap: anywhere;\r
}\r
\r
.xs-candidate__sub {\r
  color: var(--xs-color-text-secondary);\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
  margin-top: 2px;\r
}\r
\r
.xs-candidate__scores {\r
  display: grid;\r
  grid-template-columns: repeat(3, minmax(0, 1fr));\r
  gap: var(--xs-spacing-8);\r
}\r
\r
.xs-score {\r
  border: 1px solid var(--xs-color-border-subtle);\r
  border-radius: var(--xs-radius-md);\r
  padding: var(--xs-spacing-8) var(--xs-spacing-12);\r
  background: var(--xs-color-bg-subtle);\r
  min-width: 0;\r
}\r
\r
.xs-score__label {\r
  font-size: 11px;\r
  color: var(--xs-color-text-secondary);\r
  line-height: 16px;\r
}\r
\r
.xs-score__value {\r
  font-family: var(--xs-typography-family-mono);\r
  font-variant-numeric: tabular-nums;\r
  font-size: 16px;\r
  font-weight: var(--xs-typography-weight-bold);\r
  line-height: 24px;\r
  color: var(--xs-color-text-primary);\r
}\r
\r
.xs-score__bar {\r
  margin-top: 4px;\r
  height: 4px;\r
  border-radius: var(--xs-radius-pill);\r
  background: var(--xs-color-border-subtle);\r
  overflow: hidden;\r
}\r
\r
.xs-score__bar > span {\r
  display: block;\r
  height: 100%;\r
  background: var(--xs-color-accent);\r
  border-radius: var(--xs-radius-pill);\r
}\r
\r
.xs-score--warning .xs-score__bar > span {\r
  background: var(--xs-color-warning);\r
}\r
.xs-score--danger .xs-score__bar > span {\r
  background: var(--xs-color-danger);\r
}\r
\r
.xs-match-bar {\r
  height: 6px;\r
  border-radius: var(--xs-radius-pill);\r
  background: var(--xs-color-bg-subtle);\r
  overflow: hidden;\r
  margin-top: 6px;\r
}\r
\r
.xs-match-bar > span {\r
  display: block;\r
  height: 100%;\r
  border-radius: var(--xs-radius-pill);\r
  background: var(--xs-color-accent);\r
}\r
\r
.xs-match-bar--warning > span {\r
  background: var(--xs-color-warning);\r
}\r
.xs-match-bar--danger > span {\r
  background: var(--xs-color-danger);\r
}\r
\r
.xs-candidate__facts {\r
  display: flex;\r
  align-items: center;\r
  gap: var(--xs-spacing-8);\r
  flex-wrap: wrap;\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
  color: var(--xs-color-text-secondary);\r
}\r
\r
.xs-candidate__tags {\r
  display: flex;\r
  align-items: center;\r
  gap: 4px;\r
  flex-wrap: wrap;\r
}\r
\r
.xs-candidate__details {\r
  border-top: 1px solid var(--xs-color-border-subtle);\r
  padding-top: var(--xs-spacing-12);\r
}\r
\r
.xs-candidate__details > summary {\r
  cursor: pointer;\r
  font-size: var(--xs-typography-scale-label-font-size);\r
  font-weight: var(--xs-typography-weight-semibold);\r
  color: var(--xs-color-text-primary);\r
  min-height: 32px;\r
  display: flex;\r
  align-items: center;\r
  gap: 6px;\r
  list-style: none;\r
}\r
\r
.xs-candidate__details > summary::-webkit-details-marker {\r
  display: none;\r
}\r
\r
.xs-candidate__details > summary::before {\r
  content: '+';\r
  font-family: var(--xs-typography-family-mono);\r
  width: 16px;\r
  color: var(--xs-color-text-secondary);\r
}\r
\r
.xs-candidate__details[open] > summary::before {\r
  content: '−';\r
}\r
\r
.xs-subsection {\r
  margin-top: var(--xs-spacing-16);\r
}\r
\r
.xs-subsection__title {\r
  font-size: var(--xs-typography-scale-label-font-size);\r
  font-weight: var(--xs-typography-weight-semibold);\r
  margin-bottom: var(--xs-spacing-8);\r
  display: flex;\r
  align-items: center;\r
  gap: 6px;\r
  flex-wrap: wrap;\r
}\r
\r
.xs-matrix-wrap {\r
  overflow-x: auto;\r
  border: 1px solid var(--xs-color-border-subtle);\r
  border-radius: var(--xs-radius-md);\r
}\r
\r
.xs-matrix-wrap .xs-table {\r
  min-width: 460px;\r
}\r
\r
.xs-gates {\r
  display: grid;\r
  grid-template-columns: repeat(3, minmax(0, 1fr));\r
  gap: var(--xs-spacing-12);\r
}\r
\r
.xs-gate {\r
  border: 1px solid var(--xs-color-border-subtle);\r
  border-radius: var(--xs-radius-md);\r
  padding: var(--xs-spacing-12);\r
  background: var(--xs-color-bg-page);\r
  min-width: 0;\r
}\r
\r
.xs-gate__name {\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
  color: var(--xs-color-text-secondary);\r
  display: flex;\r
  align-items: center;\r
  gap: 4px;\r
}\r
\r
.xs-gate__status {\r
  font-size: var(--xs-typography-scale-label-font-size);\r
  font-weight: var(--xs-typography-weight-semibold);\r
  margin-top: 4px;\r
  display: flex;\r
  align-items: center;\r
  gap: 6px;\r
  flex-wrap: wrap;\r
}\r
\r
.xs-gate__meta {\r
  font-size: 11px;\r
  color: var(--xs-color-text-secondary);\r
  line-height: 16px;\r
  margin-top: 4px;\r
  overflow-wrap: anywhere;\r
}\r
\r
.xs-evidence-list {\r
  display: flex;\r
  flex-direction: column;\r
  gap: var(--xs-spacing-8);\r
}\r
\r
.xs-evidence {\r
  display: flex;\r
  align-items: flex-start;\r
  gap: var(--xs-spacing-8);\r
  padding: var(--xs-spacing-12);\r
  border: 1px solid var(--xs-color-border-subtle);\r
  border-radius: var(--xs-radius-md);\r
  background: var(--xs-color-bg-page);\r
  text-align: left;\r
  width: 100%;\r
  cursor: pointer;\r
  color: var(--xs-color-text-primary);\r
}\r
\r
.xs-evidence:hover {\r
  background: var(--xs-color-bg-subtle);\r
}\r
\r
.xs-evidence--static {\r
  cursor: default;\r
}\r
\r
.xs-evidence--static:hover {\r
  background: var(--xs-color-bg-page);\r
}\r
\r
.xs-evidence__body {\r
  flex: 1 1 auto;\r
  min-width: 0;\r
}\r
\r
.xs-evidence__title {\r
  font-size: var(--xs-typography-scale-label-font-size);\r
  font-weight: var(--xs-typography-weight-medium);\r
  overflow-wrap: anywhere;\r
}\r
\r
.xs-evidence__meta {\r
  font-size: 11px;\r
  color: var(--xs-color-text-secondary);\r
  line-height: 16px;\r
  margin-top: 2px;\r
  overflow-wrap: anywhere;\r
}\r
\r
.xs-evidence__quote {\r
  margin-top: 6px;\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
  line-height: var(--xs-typography-scale-caption-line-height);\r
  color: var(--xs-color-text-secondary);\r
  border-left: 2px solid var(--xs-color-cobalt);\r
  padding-left: var(--xs-spacing-8);\r
  overflow-wrap: anywhere;\r
}\r
\r
.xs-annotation {\r
  padding: var(--xs-spacing-12);\r
  border: 1px solid var(--xs-color-border-subtle);\r
  border-radius: var(--xs-radius-md);\r
  background: var(--xs-color-bg-subtle);\r
}\r
\r
.xs-annotation__meta {\r
  font-size: 11px;\r
  color: var(--xs-color-text-secondary);\r
  display: flex;\r
  gap: var(--xs-spacing-8);\r
  flex-wrap: wrap;\r
  margin-bottom: 4px;\r
}\r
\r
.xs-feedback-grid {\r
  display: grid;\r
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);\r
  gap: 0 var(--xs-spacing-16);\r
}\r
\r
.xs-rating {\r
  display: flex;\r
  align-items: center;\r
  gap: 6px;\r
  flex-wrap: wrap;\r
}\r
\r
.xs-rating__btn {\r
  display: inline-flex;\r
  flex-direction: column;\r
  align-items: center;\r
  justify-content: center;\r
  gap: 2px;\r
  min-width: 56px;\r
  height: 56px;\r
  border: 1px solid var(--xs-color-border-subtle);\r
  border-radius: var(--xs-radius-md);\r
  background: var(--xs-color-bg-page);\r
  color: var(--xs-color-text-secondary);\r
  cursor: pointer;\r
  font-size: 11px;\r
}\r
\r
.xs-rating__btn:hover {\r
  background: var(--xs-color-bg-subtle);\r
}\r
\r
.xs-rating__btn[aria-pressed='true'] {\r
  border: 2px solid var(--xs-color-brand);\r
  color: var(--xs-color-text-primary);\r
  background: var(--xs-color-bg-subtle);\r
  font-weight: var(--xs-typography-weight-semibold);\r
}\r
\r
/* ---------- 知识库 ---------- */\r
\r
.xs-stat-row {\r
  display: grid;\r
  grid-template-columns: repeat(4, minmax(0, 1fr));\r
  gap: var(--xs-spacing-12);\r
  margin-bottom: var(--xs-spacing-16);\r
}\r
\r
.xs-stat {\r
  border: 1px solid var(--xs-color-border-subtle);\r
  border-radius: var(--xs-radius-lg);\r
  padding: var(--xs-spacing-12) var(--xs-spacing-16);\r
  background: var(--xs-color-bg-page);\r
  min-width: 0;\r
}\r
\r
.xs-stat__label {\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
  color: var(--xs-color-text-secondary);\r
  display: flex;\r
  align-items: center;\r
  gap: 4px;\r
  flex-wrap: wrap;\r
}\r
\r
.xs-stat__value {\r
  font-family: var(--xs-typography-family-mono);\r
  font-size: 24px;\r
  line-height: 32px;\r
  font-weight: var(--xs-typography-weight-bold);\r
  font-variant-numeric: tabular-nums;\r
  margin-top: 2px;\r
}\r
\r
.xs-stat__meta {\r
  font-size: 11px;\r
  color: var(--xs-color-text-tertiary);\r
  line-height: 16px;\r
}\r
\r
.xs-chunk {\r
  border: 1px solid var(--xs-color-border-subtle);\r
  border-radius: var(--xs-radius-md);\r
  padding: var(--xs-spacing-12);\r
  background: var(--xs-color-bg-page);\r
  margin-bottom: var(--xs-spacing-8);\r
}\r
\r
.xs-chunk__meta {\r
  display: flex;\r
  align-items: center;\r
  gap: var(--xs-spacing-8);\r
  flex-wrap: wrap;\r
  font-size: 11px;\r
  color: var(--xs-color-text-secondary);\r
  font-family: var(--xs-typography-family-mono);\r
  margin-bottom: 4px;\r
}\r
\r
.xs-chunk__text {\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
  line-height: var(--xs-typography-scale-caption-line-height);\r
  overflow-wrap: anywhere;\r
  white-space: pre-wrap;\r
  color: var(--xs-color-text-primary);\r
}\r
\r
.xs-search-result {\r
  border: 1px solid var(--xs-color-border-subtle);\r
  border-radius: var(--xs-radius-md);\r
  padding: var(--xs-spacing-12);\r
  margin-bottom: var(--xs-spacing-8);\r
  background: var(--xs-color-bg-page);\r
}\r
\r
.xs-search-result__head {\r
  display: flex;\r
  align-items: flex-start;\r
  justify-content: space-between;\r
  gap: var(--xs-spacing-8);\r
  flex-wrap: wrap;\r
}\r
\r
.xs-search-result__score {\r
  font-family: var(--xs-typography-family-mono);\r
  font-size: var(--xs-typography-scale-version-font-size);\r
  background: var(--xs-color-bg-subtle);\r
  border-radius: var(--xs-radius-pill);\r
  padding: 1px 8px;\r
  white-space: nowrap;\r
}\r
\r
/* ---------- 基础资料 / 导入 ---------- */\r
\r
.xs-import-progress {\r
  display: flex;\r
  flex-direction: column;\r
  gap: var(--xs-spacing-12);\r
}\r
\r
.xs-import-counts {\r
  display: grid;\r
  grid-template-columns: repeat(4, minmax(0, 1fr));\r
  gap: var(--xs-spacing-8);\r
}\r
\r
.xs-import-count {\r
  border: 1px solid var(--xs-color-border-subtle);\r
  border-radius: var(--xs-radius-md);\r
  padding: var(--xs-spacing-8) var(--xs-spacing-12);\r
  background: var(--xs-color-bg-subtle);\r
}\r
\r
.xs-import-count__label {\r
  font-size: 11px;\r
  color: var(--xs-color-text-secondary);\r
}\r
\r
.xs-import-count__value {\r
  font-family: var(--xs-typography-family-mono);\r
  font-size: 18px;\r
  font-weight: var(--xs-typography-weight-bold);\r
  font-variant-numeric: tabular-nums;\r
}\r
\r
.xs-map-grid {\r
  display: grid;\r
  grid-template-columns: repeat(2, minmax(0, 1fr));\r
  gap: var(--xs-spacing-8) var(--xs-spacing-12);\r
}\r
\r
.xs-map-item {\r
  display: flex;\r
  flex-direction: column;\r
  gap: 4px;\r
  min-width: 0;\r
}\r
\r
.xs-map-item__label {\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
  font-weight: var(--xs-typography-weight-medium);\r
  color: var(--xs-color-text-secondary);\r
  overflow-wrap: anywhere;\r
}\r
\r
.xs-map-item .xs-select {\r
  height: 36px;\r
  min-height: 36px;\r
}\r
\r
.xs-product-thumb {\r
  width: 100%;\r
  max-width: 220px;\r
  aspect-ratio: 4 / 3;\r
  object-fit: cover;\r
  border-radius: var(--xs-radius-md);\r
  border: 1px solid var(--xs-color-border-subtle);\r
  background: var(--xs-color-bg-subtle);\r
}\r
\r
.xs-mask {\r
  letter-spacing: 0.08em;\r
  color: var(--xs-color-text-tertiary);\r
}\r
\r
/* ---------- 系统配置 ---------- */\r
\r
.xs-settings-section {\r
  display: flex;\r
  flex-direction: column;\r
  gap: var(--xs-spacing-16);\r
}\r
\r
.xs-settings-card {\r
  border: 1px solid var(--xs-color-border-subtle);\r
  border-radius: var(--xs-radius-lg);\r
  padding: var(--xs-spacing-20);\r
  background: var(--xs-color-bg-page);\r
}\r
\r
.xs-settings-card__head {\r
  display: flex;\r
  align-items: flex-start;\r
  justify-content: space-between;\r
  gap: var(--xs-spacing-12);\r
  margin-bottom: var(--xs-spacing-12);\r
  flex-wrap: wrap;\r
}\r
\r
.xs-settings-card__title {\r
  font-size: var(--xs-typography-scale-card-title-font-size);\r
  font-weight: var(--xs-typography-scale-card-title-font-weight);\r
  line-height: var(--xs-typography-scale-card-title-line-height);\r
}\r
\r
.xs-settings-card__desc {\r
  color: var(--xs-color-text-secondary);\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
  line-height: var(--xs-typography-scale-caption-line-height);\r
  margin-top: 2px;\r
  max-width: 72ch;\r
}\r
\r
.xs-cron-hint {\r
  font-family: var(--xs-typography-family-mono);\r
  font-size: 11px;\r
  color: var(--xs-color-text-secondary);\r
  line-height: 16px;\r
  margin-top: 2px;\r
}\r
\r
.xs-code {\r
  font-family: var(--xs-typography-family-mono);\r
  font-size: var(--xs-typography-scale-version-font-size);\r
  background: var(--xs-color-bg-subtle);\r
  border-radius: var(--xs-radius-sm);\r
  padding: 1px 5px;\r
  overflow-wrap: anywhere;\r
}\r
\r
/* ---------- 帮助 / 快捷键 ---------- */\r
\r
.xs-help-grid {\r
  display: grid;\r
  grid-template-columns: repeat(2, minmax(0, 1fr));\r
  gap: var(--xs-spacing-16);\r
}\r
\r
.xs-kbd {\r
  display: inline-block;\r
  font-family: var(--xs-typography-family-mono);\r
  font-size: 11px;\r
  line-height: 16px;\r
  border: 1px solid var(--xs-color-border);\r
  border-bottom-width: 2px;\r
  border-radius: var(--xs-radius-sm);\r
  padding: 0 5px;\r
  background: var(--xs-color-bg-subtle);\r
  color: var(--xs-color-text-primary);\r
  white-space: nowrap;\r
}\r
\r
.xs-help-list {\r
  display: flex;\r
  flex-direction: column;\r
  gap: 6px;\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
}\r
\r
.xs-help-list__row {\r
  display: flex;\r
  align-items: center;\r
  justify-content: space-between;\r
  gap: var(--xs-spacing-8);\r
}\r
\r
/* ---------- 设置里的角色矩阵 / 用户行 ---------- */\r
\r
.xs-inline-actions {\r
  display: flex;\r
  align-items: center;\r
  gap: var(--xs-spacing-4);\r
  flex-wrap: wrap;\r
}\r
\r
.xs-perm-banner {\r
  display: flex;\r
  flex-direction: column;\r
  align-items: center;\r
  text-align: center;\r
  gap: var(--xs-spacing-8);\r
  padding: var(--xs-spacing-48) var(--xs-spacing-20);\r
  max-width: 560px;\r
  margin: 0 auto;\r
}\r
\r
.xs-perm-banner__icon {\r
  width: 48px;\r
  height: 48px;\r
  border-radius: var(--xs-radius-lg);\r
  background: var(--xs-color-warning-soft);\r
  color: var(--xs-color-warning);\r
  display: inline-flex;\r
  align-items: center;\r
  justify-content: center;\r
}\r
\r
/* ---------- 图片候选 / 参考图 ---------- */\r
\r
.xs-image-candidates {\r
  display: grid;\r
  grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));\r
  gap: var(--xs-spacing-8);\r
}\r
\r
.xs-image-candidate {\r
  border: 1px solid var(--xs-color-border-subtle);\r
  border-radius: var(--xs-radius-md);\r
  padding: var(--xs-spacing-8);\r
  background: var(--xs-color-bg-page);\r
  min-width: 0;\r
}\r
\r
.xs-image-candidate img {\r
  width: 100%;\r
  aspect-ratio: 1;\r
  object-fit: cover;\r
  border-radius: var(--xs-radius-sm);\r
  background: var(--xs-color-bg-subtle);\r
  display: block;\r
}\r
\r
.xs-image-candidate__meta {\r
  font-size: 11px;\r
  line-height: 16px;\r
  color: var(--xs-color-text-secondary);\r
  margin-top: 4px;\r
  overflow-wrap: anywhere;\r
}\r
\r
/* ---------- 响应式 ---------- */\r
\r
@media (max-width: 1279px) {\r
  .xs-topsearch input {\r
    width: 110px;\r
  }\r
  .xs-topbar__inner {\r
    gap: var(--xs-spacing-12);\r
  }\r
  .xs-home-grid {\r
    grid-template-columns: minmax(0, 1fr);\r
  }\r
  .xs-aside {\r
    position: static;\r
  }\r
}\r
\r
@media (max-width: 1100px) {\r
  .xs-kpi-grid {\r
    grid-template-columns: repeat(2, minmax(0, 1fr));\r
  }\r
  .xs-stat-row {\r
    grid-template-columns: repeat(2, minmax(0, 1fr));\r
  }\r
  .xs-topsearch {\r
    display: none;\r
  }\r
}\r
\r
@media (max-width: 959px) {\r
  .xs-topbar {\r
    height: auto;\r
  }\r
  .xs-topbar__inner {\r
    height: auto;\r
    flex-wrap: wrap;\r
    padding: var(--xs-spacing-8) var(--xs-spacing-16);\r
    row-gap: var(--xs-spacing-4);\r
  }\r
  .xs-brand {\r
    order: 1;\r
  }\r
  .xs-topbar__utils {\r
    order: 2;\r
    margin-left: auto;\r
  }\r
  .xs-nav {\r
    order: 3;\r
    width: 100%;\r
    flex: 0 0 100%;\r
    padding-bottom: 2px;\r
  }\r
  .xs-main {\r
    padding: var(--xs-spacing-20) var(--xs-spacing-16) var(--xs-spacing-40);\r
  }\r
  .xs-footer {\r
    padding: 0 var(--xs-spacing-16) var(--xs-spacing-24);\r
  }\r
  .xs-filterbar__actions {\r
    margin-left: 0;\r
  }\r
  .xs-form-grid,\r
  .xs-form-grid--3,\r
  .xs-feedback-grid {\r
    grid-template-columns: minmax(0, 1fr);\r
  }\r
  .xs-gates {\r
    grid-template-columns: minmax(0, 1fr);\r
  }\r
  .xs-help-grid {\r
    grid-template-columns: minmax(0, 1fr);\r
  }\r
  .xs-map-grid {\r
    grid-template-columns: minmax(0, 1fr);\r
  }\r
  .xs-import-counts {\r
    grid-template-columns: repeat(2, minmax(0, 1fr));\r
  }\r
  .xs-detail-list--cols-3 {\r
    grid-template-columns: repeat(2, minmax(0, 1fr));\r
  }\r
  .xs-detail-list--cols-2 {\r
    grid-template-columns: repeat(2, minmax(0, 1fr));\r
  }\r
  .xs-demo-pill {\r
    padding: 0 7px;\r
    font-size: 11px;\r
  }\r
  .xs-user-btn__name {\r
    display: none;\r
  }\r
}\r
\r
@media (max-width: 767px) {\r
  .xs-page-header {\r
    align-items: flex-start;\r
    flex-direction: column;\r
  }\r
  .xs-page-header__actions {\r
    width: 100%;\r
  }\r
  .xs-kpi-grid {\r
    grid-template-columns: minmax(0, 1fr);\r
  }\r
  .xs-detail-list,\r
  .xs-detail-list--cols-2,\r
  .xs-detail-list--cols-3 {\r
    grid-template-columns: minmax(0, 1fr);\r
  }\r
  .xs-card {\r
    padding: var(--xs-spacing-16);\r
  }\r
  .xs-overlay {\r
    padding: var(--xs-spacing-8);\r
  }\r
  .xs-overlay--dialog {\r
    padding: var(--xs-spacing-8);\r
  }\r
  .xs-dialog {\r
    max-height: calc(100vh - 16px);\r
    max-height: calc(100dvh - 16px);\r
    border-radius: var(--xs-radius-lg);\r
  }\r
  .xs-dialog__head {\r
    padding: var(--xs-spacing-16) var(--xs-spacing-16) var(--xs-spacing-8);\r
  }\r
  .xs-dialog__body {\r
    padding: var(--xs-spacing-8) var(--xs-spacing-16) var(--xs-spacing-16);\r
  }\r
  .xs-dialog__footer {\r
    padding: var(--xs-spacing-12) var(--xs-spacing-16);\r
  }\r
  .xs-drawer,\r
  .xs-drawer--sm,\r
  .xs-drawer--md,\r
  .xs-drawer--lg {\r
    width: 100%;\r
    max-width: 100vw;\r
  }\r
  .xs-candidate__scores {\r
    grid-template-columns: repeat(2, minmax(0, 1fr));\r
  }\r
  .xs-toaster {\r
    top: auto;\r
    bottom: var(--xs-spacing-12);\r
    right: var(--xs-spacing-12);\r
    left: var(--xs-spacing-12);\r
    width: auto;\r
  }\r
  .xs-nav__item {\r
    padding: 0 var(--xs-spacing-8);\r
    font-size: 13px;\r
  }\r
  .xs-stat-row {\r
    grid-template-columns: repeat(2, minmax(0, 1fr));\r
  }\r
  .xs-rating__btn {\r
    min-width: 48px;\r
  }\r
  .xs-home-hero__title {\r
    font-size: 22px;\r
    line-height: 30px;\r
  }\r
}\r
\r
@media (max-width: 380px) {\r
  .xs-stat-row,\r
  .xs-import-counts {\r
    grid-template-columns: minmax(0, 1fr);\r
  }\r
  .xs-btn {\r
    padding: 0 var(--xs-spacing-12);\r
  }\r
  .xs-topbar__inner {\r
    padding-left: var(--xs-spacing-8);\r
    padding-right: var(--xs-spacing-8);\r
    gap: var(--xs-spacing-4);\r
  }\r
}\r
\r
/* 触屏 / 粗指针：扩大热区 */\r
@media (pointer: coarse) {\r
  .xs-icon-btn {\r
    width: 44px;\r
    height: 44px;\r
  }\r
  .xs-btn {\r
    min-height: 44px;\r
  }\r
  .xs-pill {\r
    height: 44px;\r
  }\r
  .xs-chip {\r
    min-height: 40px;\r
  }\r
}\r
\r
/* 减少动效 */\r
@media (prefers-reduced-motion: reduce) {\r
  .xs-app *,\r
  .xs-app *::before,\r
  .xs-app *::after {\r
    animation-duration: var(--xs-motion-reduced-motion-duration) !important;\r
    animation-iteration-count: 1 !important;\r
    transition-duration: var(--xs-motion-reduced-motion-duration) !important;\r
    scroll-behavior: auto !important;\r
  }\r
  .xs-skeleton {\r
    animation: none;\r
  }\r
}\r
\r
/* 打印：隐藏交互元素 */\r
@media print {\r
  .xs-topbar,\r
  .xs-footer,\r
  .xs-toaster,\r
  .xs-overlay,\r
  .xs-btn,\r
  .xs-icon-btn {\r
    display: none !important;\r
  }\r
  .xs-main {\r
    padding: 0;\r
    max-width: none;\r
  }\r
}\r
\r
/* ---------- 需求对话框 / 画像 / 缺口 / 对话（补充） ---------- */\r
\r
.xs-field--full {\r
  grid-column: 1 / -1;\r
  width: 100%;\r
}\r
\r
.xs-req-modal .xs-dialog__body {\r
  padding-top: 4px;\r
}\r
\r
.xs-req-modal__inner {\r
  outline: none;\r
}\r
\r
.xs-req-steps {\r
  display: flex;\r
  align-items: center;\r
  gap: var(--xs-spacing-8);\r
  flex-wrap: wrap;\r
  list-style: none;\r
  margin: 0 0 var(--xs-spacing-16);\r
  padding: 0 0 var(--xs-spacing-12);\r
  border-bottom: 1px solid var(--xs-color-border-subtle);\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
  color: var(--xs-color-text-tertiary);\r
}\r
\r
.xs-req-steps li {\r
  display: inline-flex;\r
  align-items: center;\r
  gap: 6px;\r
  white-space: nowrap;\r
}\r
\r
.xs-req-steps li.is-current {\r
  color: var(--xs-color-text-primary);\r
  font-weight: var(--xs-typography-weight-semibold);\r
}\r
\r
.xs-req-steps li.is-done {\r
  color: var(--xs-color-text-secondary);\r
}\r
\r
.xs-req-steps li + li::before {\r
  content: '';\r
  width: 18px;\r
  height: 1px;\r
  background: var(--xs-color-border-subtle);\r
  display: inline-block;\r
  margin-right: 2px;\r
}\r
\r
.xs-req-steps__num {\r
  width: 22px;\r
  height: 22px;\r
  border-radius: var(--xs-radius-pill);\r
  border: 1px solid var(--xs-color-border);\r
  display: inline-flex;\r
  align-items: center;\r
  justify-content: center;\r
  font-family: var(--xs-typography-family-mono);\r
  font-size: 11px;\r
  color: var(--xs-color-text-secondary);\r
  background: var(--xs-color-bg-page);\r
  flex: 0 0 auto;\r
}\r
\r
.xs-req-steps li.is-current .xs-req-steps__num {\r
  border: 2px solid var(--xs-color-brand);\r
  color: var(--xs-color-text-primary);\r
}\r
\r
.xs-req-steps li.is-done .xs-req-steps__num {\r
  background: var(--xs-color-brand);\r
  border-color: var(--xs-color-brand);\r
  color: var(--xs-color-text-inverse);\r
}\r
\r
.xs-req-confirm {\r
  display: flex;\r
  align-items: center;\r
  justify-content: space-between;\r
  gap: var(--xs-spacing-16);\r
  flex-wrap: wrap;\r
  padding: var(--xs-spacing-16);\r
  border: 1px solid var(--xs-color-border-subtle);\r
  border-radius: var(--xs-radius-lg);\r
  background: var(--xs-color-bg-subtle);\r
}\r
\r
.xs-req-success {\r
  display: flex;\r
  align-items: flex-start;\r
  gap: var(--xs-spacing-12);\r
  padding: var(--xs-spacing-16);\r
  border: 1px solid var(--xs-color-border-subtle);\r
  border-left: 3px solid var(--xs-color-accent);\r
  border-radius: var(--xs-radius-lg);\r
  background: var(--xs-color-accent-soft);\r
  flex-wrap: wrap;\r
}\r
\r
.xs-req-success__icon {\r
  color: var(--xs-color-accent-text);\r
  flex: 0 0 auto;\r
  margin-top: 1px;\r
}\r
\r
.xs-profile {\r
  display: flex;\r
  flex-direction: column;\r
  gap: var(--xs-spacing-12);\r
}\r
\r
.xs-profile__block {\r
  border: 1px solid var(--xs-color-border-subtle);\r
  border-radius: var(--xs-radius-md);\r
  padding: var(--xs-spacing-12);\r
  background: var(--xs-color-bg-page);\r
  min-width: 0;\r
}\r
\r
.xs-profile__title {\r
  display: flex;\r
  align-items: center;\r
  gap: 6px;\r
  flex-wrap: wrap;\r
  font-size: var(--xs-typography-scale-label-font-size);\r
  font-weight: var(--xs-typography-weight-semibold);\r
  margin-bottom: var(--xs-spacing-8);\r
  color: var(--xs-color-text-primary);\r
}\r
\r
.xs-profile__scenario {\r
  display: flex;\r
  align-items: center;\r
  gap: 6px;\r
  flex-wrap: wrap;\r
  font-size: var(--xs-typography-scale-label-font-size);\r
  margin-bottom: var(--xs-spacing-8);\r
  overflow-wrap: anywhere;\r
}\r
\r
.xs-profile__grid {\r
  display: grid;\r
  grid-template-columns: repeat(2, minmax(0, 1fr));\r
  gap: var(--xs-spacing-8) var(--xs-spacing-16);\r
  margin: 0;\r
}\r
\r
.xs-profile__grid dt {\r
  font-size: 11px;\r
  line-height: 16px;\r
  color: var(--xs-color-text-secondary);\r
}\r
\r
.xs-profile__grid dd {\r
  margin: 2px 0 0;\r
  overflow-wrap: anywhere;\r
  font-size: var(--xs-typography-scale-body-font-size);\r
}\r
\r
.xs-profile__list {\r
  display: flex;\r
  flex-direction: column;\r
  gap: 6px;\r
  margin: 0;\r
  padding: 0;\r
  list-style: none;\r
}\r
\r
.xs-profile__list li {\r
  display: flex;\r
  align-items: flex-start;\r
  gap: 6px;\r
  overflow-wrap: anywhere;\r
  font-size: var(--xs-typography-scale-body-font-size);\r
  line-height: var(--xs-typography-scale-body-line-height);\r
}\r
\r
.xs-profile__list li > .xs-icon {\r
  margin-top: 4px;\r
  color: var(--xs-color-text-secondary);\r
  flex: 0 0 auto;\r
}\r
\r
.xs-profile__list li .xs-badge {\r
  margin-left: 4px;\r
}\r
\r
.xs-gap-list {\r
  display: flex;\r
  flex-direction: column;\r
  gap: var(--xs-spacing-8);\r
}\r
\r
.xs-gap {\r
  border: 1px solid var(--xs-color-border-subtle);\r
  border-radius: var(--xs-radius-md);\r
  padding: var(--xs-spacing-12);\r
  background: var(--xs-color-bg-page);\r
  display: flex;\r
  flex-direction: column;\r
  gap: var(--xs-spacing-8);\r
  min-width: 0;\r
}\r
\r
.xs-gap--highlight {\r
  border-color: var(--xs-color-warning);\r
  box-shadow: 0 0 0 2px var(--xs-color-warning-soft);\r
}\r
\r
.xs-gap__head {\r
  display: flex;\r
  align-items: flex-start;\r
  gap: var(--xs-spacing-8);\r
}\r
\r
.xs-gap__num {\r
  width: 22px;\r
  height: 22px;\r
  border-radius: var(--xs-radius-pill);\r
  background: var(--xs-color-cobalt-soft);\r
  color: var(--xs-color-info);\r
  display: inline-flex;\r
  align-items: center;\r
  justify-content: center;\r
  font-family: var(--xs-typography-family-mono);\r
  font-size: 11px;\r
  font-weight: var(--xs-typography-weight-bold);\r
  flex: 0 0 auto;\r
}\r
\r
.xs-gap__q {\r
  display: flex;\r
  align-items: center;\r
  gap: 6px;\r
  flex-wrap: wrap;\r
  font-size: var(--xs-typography-scale-body-font-size);\r
  font-weight: var(--xs-typography-weight-medium);\r
  overflow-wrap: anywhere;\r
}\r
\r
.xs-gap__hint {\r
  font-size: var(--xs-typography-scale-caption-font-size);\r
  line-height: var(--xs-typography-scale-caption-line-height);\r
  color: var(--xs-color-text-secondary);\r
  margin-top: 4px;\r
  overflow-wrap: anywhere;\r
}\r
\r
.xs-gap__options {\r
  display: flex;\r
  align-items: center;\r
  gap: 6px;\r
  flex-wrap: wrap;\r
}\r
\r
.xs-chip--selected {\r
  background: var(--xs-color-brand);\r
  border-color: var(--xs-color-brand);\r
  color: var(--xs-color-text-inverse);\r
  font-weight: var(--xs-typography-weight-semibold);\r
}\r
\r
.xs-chip--selected:hover {\r
  background: var(--xs-color-brand-hover);\r
  border-color: var(--xs-color-brand-hover);\r
  color: var(--xs-color-text-inverse);\r
}\r
\r
.xs-chip:disabled {\r
  opacity: 0.6;\r
  cursor: not-allowed;\r
}\r
\r
.xs-gap__free .xs-input {\r
  height: 34px;\r
  min-height: 34px;\r
  font-size: 13px;\r
}\r
\r
.xs-gap__verify {\r
  font-size: 11px;\r
  line-height: 16px;\r
  color: var(--xs-color-text-secondary);\r
  overflow-wrap: anywhere;\r
}\r
\r
.xs-image-candidates-wrap {\r
  display: flex;\r
  flex-direction: column;\r
  gap: var(--xs-spacing-8);\r
}\r
\r
.xs-image-candidate__noimg {\r
  width: 100%;\r
  aspect-ratio: 1;\r
  border-radius: var(--xs-radius-sm);\r
  background: var(--xs-color-bg-subtle);\r
  color: var(--xs-color-text-tertiary);\r
  display: flex;\r
  align-items: center;\r
  justify-content: center;\r
  font-size: 11px;\r
}\r
\r
.xs-file--upload {\r
  align-items: flex-start;\r
}\r
\r
.xs-file--upload .xs-file__thumb {\r
  width: 52px;\r
  height: 52px;\r
}\r
\r
.xs-chat {\r
  display: flex;\r
  flex-direction: column;\r
  gap: var(--xs-spacing-8);\r
}\r
\r
.xs-msg {\r
  max-width: 92%;\r
  border-radius: var(--xs-radius-lg);\r
  padding: var(--xs-spacing-8) var(--xs-spacing-12);\r
  font-size: var(--xs-typography-scale-body-font-size);\r
  line-height: var(--xs-typography-scale-body-line-height);\r
  overflow-wrap: anywhere;\r
}\r
\r
.xs-msg--user {\r
  align-self: flex-end;\r
  background: var(--xs-color-bg-subtle);\r
  border: 1px solid var(--xs-color-border-subtle);\r
}\r
\r
.xs-msg--assistant {\r
  align-self: flex-start;\r
  background: var(--xs-color-bg-page);\r
  border: 1px solid var(--xs-color-border-subtle);\r
}\r
\r
.xs-msg__meta {\r
  font-size: 11px;\r
  line-height: 16px;\r
  color: var(--xs-color-text-tertiary);\r
  margin-bottom: 2px;\r
}\r
\r
.xs-msg__content {\r
  white-space: pre-wrap;\r
  overflow-wrap: anywhere;\r
}\r
\r
.xs-gates-card {\r
  margin-bottom: 0;\r
}\r
\r
.xs-fb-result {\r
  border-left: 3px solid var(--xs-color-cobalt);\r
}\r
\r
@media (max-width: 767px) {\r
  .xs-profile__grid {\r
    grid-template-columns: minmax(0, 1fr);\r
  }\r
  .xs-req-confirm {\r
    align-items: flex-start;\r
    flex-direction: column;\r
  }\r
  .xs-req-steps li + li::before {\r
    width: 10px;\r
  }\r
  .xs-msg {\r
    max-width: 100%;\r
  }\r
  .xs-req-steps {\r
    font-size: 11px;\r
    gap: 6px;\r
  }\r
}\r
\r
/* ---------- 导入向导 / 基础资料 / 设置 补充 ---------- */\r
\r
.xs-import-counts {\r
  margin-top: 2px;\r
}\r
\r
.xs-settings-card .xs-switch {\r
  margin-bottom: 4px;\r
}\r
\r
.xs-subsection .xs-matrix-wrap .xs-table {\r
  min-width: 520px;\r
}\r
\r
.xs-menu__item .xs-icon,\r
.xs-popover__item .xs-icon {\r
  flex: 0 0 auto;\r
}\r
\r
/* 抽屉内嵌套的 Card 去除多余阴影，避免层层嵌套过重 */\r
.xs-drawer .xs-card {\r
  box-shadow: none;\r
  padding: var(--xs-spacing-16);\r
}\r
\r
.xs-drawer .xs-card__head {\r
  margin-bottom: var(--xs-spacing-12);\r
}\r
\r
/* 表单在窄屏下的热区与可读性 */\r
@media (max-width: 380px) {\r
  .xs-dialog__title {\r
    font-size: 18px;\r
    line-height: 26px;\r
  }\r
  .xs-drawer__body {\r
    padding-left: var(--xs-spacing-12);\r
    padding-right: var(--xs-spacing-12);\r
  }\r
}\r
\r
/* 加载/禁用按钮内的 spinner 对齐 */\r
.xs-btn[aria-busy='true'] {\r
  cursor: progress;\r
}\r
\r
/* 深色不做适配：工作台仅浅色主题；不使用 filter 反色 */\r
\r
/* ---------- 物性表：产品级阅读视图 ---------- */\r
.xs-datasheet-views {\r
  display: flex;\r
  align-items: center;\r
  flex-wrap: wrap;\r
  gap: var(--xs-spacing-8) var(--xs-spacing-12);\r
  margin: 4px 0 var(--xs-spacing-16);\r
}\r
\r
.xs-datasheet-views__group {\r
  display: inline-flex;\r
  align-items: center;\r
  gap: 2px;\r
  padding: 3px;\r
  background: var(--xs-color-bg-subtle);\r
  border: 1px solid var(--xs-color-border-subtle);\r
  border-radius: var(--xs-radius-pill);\r
}\r
\r
.xs-datasheet-views__btn {\r
  min-height: 32px;\r
  padding: 6px 14px;\r
  border: 0;\r
  border-radius: var(--xs-radius-pill);\r
  background: transparent;\r
  color: var(--xs-color-text-secondary);\r
  font-family: inherit;\r
  font-size: 13px;\r
  line-height: 20px;\r
  font-weight: 600;\r
  cursor: pointer;\r
}\r
\r
.xs-datasheet-views__btn:hover {\r
  color: var(--xs-color-text-primary);\r
}\r
\r
.xs-datasheet-views__btn--active {\r
  background: var(--xs-color-bg-page);\r
  color: var(--xs-color-text-primary);\r
  box-shadow: var(--xs-shadow-card);\r
}\r
\r
.xs-datasheet-views__btn:focus-visible {\r
  outline: var(--xs-focus-ring-width) var(--xs-focus-ring-style) var(--xs-focus-ring-color);\r
  outline-offset: var(--xs-focus-ring-offset);\r
}\r
\r
.xs-datasheet {\r
  display: grid;\r
  grid-template-columns: 248px minmax(0, 1fr);\r
  gap: var(--xs-spacing-20);\r
  align-items: start;\r
  width: 100%;\r
  min-width: 0;\r
}\r
\r
.xs-datasheet__nav {\r
  position: sticky;\r
  top: calc(var(--xs-layout-top-nav-height) + var(--xs-spacing-16));\r
  display: flex;\r
  flex-direction: column;\r
  max-height: calc(100vh - var(--xs-layout-top-nav-height) - var(--xs-spacing-32));\r
  overflow: hidden;\r
  border: 1px solid var(--xs-color-border-subtle);\r
  border-radius: var(--xs-radius-lg);\r
  background: var(--xs-color-bg-page);\r
  box-shadow: var(--xs-shadow-card);\r
}\r
\r
.xs-datasheet__nav-head {\r
  display: flex;\r
  flex-direction: column;\r
  gap: var(--xs-spacing-8);\r
  padding: var(--xs-spacing-16);\r
  border-bottom: 1px solid var(--xs-color-border-subtle);\r
}\r
\r
.xs-datasheet-nav__title {\r
  display: flex;\r
  align-items: center;\r
  justify-content: space-between;\r
  gap: var(--xs-spacing-8);\r
  font-size: 14px;\r
  line-height: 20px;\r
  font-weight: 600;\r
  color: var(--xs-color-text-primary);\r
}\r
\r
.xs-datasheet-nav__count {\r
  display: inline-flex;\r
  align-items: center;\r
  justify-content: center;\r
  min-width: 24px;\r
  height: 20px;\r
  padding: 0 7px;\r
  border-radius: var(--xs-radius-pill);\r
  background: var(--xs-color-bg-subtle);\r
  color: var(--xs-color-text-secondary);\r
  font-family: var(--xs-typography-family-mono);\r
  font-size: 11px;\r
  font-weight: 600;\r
}\r
\r
.xs-datasheet-nav__hint {\r
  font-size: 11px;\r
  line-height: 16px;\r
  color: var(--xs-color-text-tertiary);\r
}\r
\r
.xs-datasheet-nav__list {\r
  display: flex;\r
  flex-direction: column;\r
  gap: 4px;\r
  flex: 1;\r
  min-height: 0;\r
  overflow-y: auto;\r
  padding: var(--xs-spacing-8);\r
}\r
\r
.xs-datasheet-nav__list > [role="listitem"] {\r
  flex: 0 0 auto;\r
  min-width: 0;\r
}\r
\r
.xs-datasheet-nav__item {\r
  display: flex;\r
  flex-direction: column;\r
  gap: 2px;\r
  width: 100%;\r
  padding: 10px 12px;\r
  border: 1px solid transparent;\r
  border-radius: var(--xs-radius-md);\r
  background: transparent;\r
  color: inherit;\r
  font: inherit;\r
  text-align: left;\r
  cursor: pointer;\r
}\r
\r
.xs-datasheet-nav__item:hover {\r
  background: var(--xs-color-bg-subtle);\r
}\r
\r
.xs-datasheet-nav__item:focus-visible {\r
  outline: var(--xs-focus-ring-width) var(--xs-focus-ring-style) var(--xs-focus-ring-color);\r
  outline-offset: -2px;\r
}\r
\r
.xs-datasheet-nav__item--active {\r
  background: var(--xs-color-info-soft);\r
  border-color: var(--xs-color-cobalt);\r
}\r
\r
.xs-datasheet-nav__item--active:hover {\r
  background: var(--xs-color-info-soft);\r
}\r
\r
.xs-datasheet-nav__grade {\r
  font-size: 13px;\r
  line-height: 20px;\r
  font-weight: 600;\r
  color: var(--xs-color-text-primary);\r
  overflow-wrap: anywhere;\r
}\r
\r
.xs-datasheet-nav__name {\r
  font-size: 12px;\r
  line-height: 18px;\r
  color: var(--xs-color-text-secondary);\r
  overflow-wrap: anywhere;\r
}\r
\r
.xs-datasheet-nav__meta {\r
  display: flex;\r
  align-items: center;\r
  justify-content: space-between;\r
  gap: var(--xs-spacing-8);\r
  margin-top: 2px;\r
  font-size: 11px;\r
  line-height: 16px;\r
  color: var(--xs-color-text-tertiary);\r
}\r
\r
.xs-datasheet-nav__meta > span:first-child {\r
  min-width: 0;\r
  overflow: hidden;\r
  text-overflow: ellipsis;\r
  white-space: nowrap;\r
}\r
\r
.xs-datasheet-nav__meta > span:last-child {\r
  flex: 0 0 auto;\r
  white-space: nowrap;\r
}\r
\r
.xs-datasheet-nav__empty {\r
  padding: var(--xs-spacing-16) var(--xs-spacing-8);\r
  font-size: 12px;\r
  line-height: 18px;\r
  color: var(--xs-color-text-tertiary);\r
  text-align: center;\r
}\r
\r
.xs-datasheet__content {\r
  min-width: 0;\r
}\r
\r
.xs-datasheet__stack {\r
  display: flex;\r
  flex-direction: column;\r
  gap: var(--xs-spacing-16);\r
  min-width: 0;\r
}\r
\r
.xs-datasheet-hero {\r
  overflow: hidden;\r
}\r
\r
.xs-datasheet-hero__body {\r
  display: flex;\r
  align-items: flex-start;\r
  gap: var(--xs-spacing-20);\r
  padding: var(--xs-spacing-20);\r
}\r
\r
.xs-datasheet-hero__media {\r
  display: flex;\r
  align-items: center;\r
  justify-content: center;\r
  flex: 0 0 96px;\r
  width: 96px;\r
  height: 96px;\r
  overflow: hidden;\r
  border: 1px solid var(--xs-color-border-subtle);\r
  border-radius: var(--xs-radius-md);\r
  background: var(--xs-color-bg-subtle);\r
}\r
\r
.xs-datasheet-photo {\r
  display: block;\r
  width: 100%;\r
  height: 100%;\r
  object-fit: cover;\r
}\r
\r
.xs-datasheet-swatch {\r
  display: flex;\r
  align-items: center;\r
  justify-content: center;\r
  width: 100%;\r
  height: 100%;\r
  padding: var(--xs-spacing-8);\r
  box-sizing: border-box;\r
  color: var(--xs-color-text-secondary);\r
  font-family: var(--xs-typography-family-mono);\r
  font-size: 12px;\r
  line-height: 16px;\r
  font-weight: 600;\r
  text-align: center;\r
  overflow-wrap: anywhere;\r
}\r
\r
.xs-datasheet-hero__main {\r
  flex: 1;\r
  min-width: 0;\r
}\r
\r
.xs-datasheet-hero__eyebrow {\r
  margin-bottom: 4px;\r
  color: var(--xs-color-text-tertiary);\r
  font-family: var(--xs-typography-family-mono);\r
  font-size: 11px;\r
  line-height: 16px;\r
  font-weight: 600;\r
  letter-spacing: 0.08em;\r
}\r
\r
.xs-datasheet-hero__titleline {\r
  display: flex;\r
  align-items: center;\r
  flex-wrap: wrap;\r
  gap: var(--xs-spacing-8);\r
}\r
\r
.xs-datasheet-hero__title {\r
  margin: 0;\r
  color: var(--xs-color-text-primary);\r
  font-size: 24px;\r
  line-height: 32px;\r
  font-weight: 700;\r
  letter-spacing: -0.02em;\r
  overflow-wrap: anywhere;\r
}\r
\r
.xs-datasheet-hero__name {\r
  margin-top: 2px;\r
  color: var(--xs-color-text-secondary);\r
  font-size: 14px;\r
  line-height: 22px;\r
  overflow-wrap: anywhere;\r
}\r
\r
.xs-datasheet-hero__meta {\r
  display: grid;\r
  grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));\r
  gap: 10px var(--xs-spacing-16);\r
  margin: 14px 0 0;\r
}\r
\r
.xs-datasheet-hero__meta > div {\r
  min-width: 0;\r
}\r
\r
.xs-datasheet-hero__meta dt {\r
  margin: 0;\r
  color: var(--xs-color-text-tertiary);\r
  font-size: 12px;\r
  line-height: 18px;\r
}\r
\r
.xs-datasheet-hero__meta dd {\r
  margin: 2px 0 0;\r
  color: var(--xs-color-text-primary);\r
  font-size: 13px;\r
  line-height: 20px;\r
  overflow-wrap: anywhere;\r
}\r
\r
.xs-datasheet-tags {\r
  display: flex;\r
  align-items: center;\r
  flex-wrap: wrap;\r
  gap: 6px;\r
  margin-top: 10px;\r
}\r
\r
.xs-datasheet-tags__label {\r
  margin-right: 2px;\r
  color: var(--xs-color-text-tertiary);\r
  font-size: 12px;\r
  line-height: 18px;\r
}\r
\r
.xs-datasheet-tag {\r
  padding: 2px 8px;\r
  border: 1px solid var(--xs-color-border-subtle);\r
  border-radius: var(--xs-radius-pill);\r
  background: var(--xs-color-bg-subtle);\r
  color: var(--xs-color-text-secondary);\r
  font-size: 12px;\r
  line-height: 18px;\r
}\r
\r
.xs-datasheet-hero__count {\r
  margin-top: 12px;\r
  color: var(--xs-color-text-tertiary);\r
  font-size: 12px;\r
  line-height: 18px;\r
}\r
\r
.xs-datasheet-tablecard {\r
  overflow: hidden;\r
  border: 1px solid var(--xs-color-border-subtle);\r
  border-radius: var(--xs-radius-lg);\r
  background: var(--xs-color-bg-page);\r
  box-shadow: var(--xs-shadow-card);\r
}\r
\r
.xs-datasheet-tablecard__head {\r
  display: flex;\r
  align-items: flex-start;\r
  justify-content: space-between;\r
  gap: var(--xs-spacing-12);\r
  padding: 18px 20px 14px;\r
  border-bottom: 1px solid var(--xs-color-border-subtle);\r
}\r
\r
.xs-datasheet-tablecard__head h2 {\r
  margin: 0;\r
  color: var(--xs-color-text-primary);\r
  font-size: 16px;\r
  line-height: 24px;\r
  font-weight: 600;\r
}\r
\r
.xs-datasheet-tablecard__head p {\r
  margin: 4px 0 0;\r
  color: var(--xs-color-text-tertiary);\r
  font-size: 12px;\r
  line-height: 18px;\r
}\r
\r
.xs-datasheet-tablecard__head > :last-child {\r
  flex: 0 0 auto;\r
}\r
\r
.xs-datasheet-table-scroll {\r
  overflow-x: auto;\r
  max-width: 100%;\r
}\r
\r
.xs-datasheet-table-scroll:focus-visible {\r
  outline: 2px solid var(--xs-color-cobalt);\r
  outline-offset: -2px;\r
}\r
\r
.xs-datasheet-table {\r
  width: 100%;\r
  min-width: 680px;\r
  border-collapse: collapse;\r
  table-layout: fixed;\r
  font-size: 13px;\r
  line-height: 20px;\r
}\r
\r
.xs-datasheet-table thead th:nth-child(1) {\r
  width: 22%;\r
}\r
\r
.xs-datasheet-table thead th:nth-child(2) {\r
  width: 22%;\r
}\r
\r
.xs-datasheet-table thead th:nth-child(3) {\r
  width: 18%;\r
}\r
\r
.xs-datasheet-table thead th:nth-child(4) {\r
  width: 24%;\r
}\r
\r
.xs-datasheet-table thead th:nth-child(5) {\r
  width: 14%;\r
}\r
\r
.xs-datasheet-table thead th {\r
  padding: 10px 14px;\r
  border-bottom: 1px solid var(--xs-color-border-subtle);\r
  background: var(--xs-color-bg-subtle);\r
  color: var(--xs-color-text-secondary);\r
  font-size: 12px;\r
  line-height: 18px;\r
  font-weight: 600;\r
  text-align: left;\r
  white-space: nowrap;\r
}\r
\r
.xs-datasheet-table td,\r
.xs-datasheet-table tbody th {\r
  padding: 11px 14px;\r
  border-bottom: 1px solid var(--xs-color-border-subtle);\r
  color: var(--xs-color-text-primary);\r
  font-size: 13px;\r
  line-height: 20px;\r
  vertical-align: top;\r
  overflow-wrap: anywhere;\r
}\r
\r
.xs-datasheet-table tbody tr:last-child td,\r
.xs-datasheet-table tbody tr:last-child th {\r
  border-bottom: 0;\r
}\r
\r
.xs-datasheet-table .xs-datasheet-group-row th {\r
  padding: 8px 14px;\r
  border-top: 1px solid var(--xs-color-border-subtle);\r
  border-bottom: 1px solid var(--xs-color-border-subtle);\r
  background: var(--xs-color-info-soft);\r
  color: var(--xs-color-info);\r
  font-size: 12px;\r
  line-height: 18px;\r
  font-weight: 700;\r
  letter-spacing: 0.02em;\r
  text-align: left;\r
}\r
\r
.xs-datasheet-table tbody:first-of-type .xs-datasheet-group-row th {\r
  border-top: 0;\r
}\r
\r
.xs-datasheet-table .xs-datasheet-prop {\r
  background: var(--xs-color-bg-page);\r
  color: var(--xs-color-text-primary);\r
  font-weight: 600;\r
}\r
\r
.xs-datasheet-prop__code {\r
  margin-top: 2px;\r
  color: var(--xs-color-text-tertiary);\r
  font-family: var(--xs-typography-family-mono);\r
  font-size: 11px;\r
  line-height: 16px;\r
  font-weight: 400;\r
  overflow-wrap: anywhere;\r
}\r
\r
.xs-datasheet-value {\r
  display: flex;\r
  align-items: center;\r
  flex-wrap: wrap;\r
  gap: 6px;\r
}\r
\r
.xs-datasheet-value__num {\r
  color: var(--xs-color-text-primary);\r
  font-family: var(--xs-typography-family-mono);\r
  font-variant-numeric: tabular-nums;\r
  font-weight: 600;\r
}\r
\r
.xs-datasheet-table .xs-datasheet-unit {\r
  color: var(--xs-color-text-secondary);\r
}\r
\r
.xs-datasheet-footnote {\r
  padding: 12px 20px 14px;\r
  border-top: 1px solid var(--xs-color-border-subtle);\r
  background: var(--xs-color-bg-subtle);\r
  color: var(--xs-color-text-tertiary);\r
  font-size: 12px;\r
  line-height: 19px;\r
}\r
\r
.xs-datasheet-footnote strong {\r
  color: var(--xs-color-text-secondary);\r
  font-weight: 600;\r
}\r
\r
.xs-datasheet .xs-empty {\r
  padding: var(--xs-spacing-24) var(--xs-spacing-16);\r
}\r
\r
@media (max-width: 900px) {\r
  .xs-datasheet {\r
    grid-template-columns: minmax(0, 1fr);\r
    gap: var(--xs-spacing-16);\r
  }\r
\r
  .xs-datasheet__nav {\r
    position: static;\r
    max-height: 280px;\r
  }\r
\r
  .xs-datasheet-hero__body {\r
    gap: var(--xs-spacing-12);\r
    padding: var(--xs-spacing-16);\r
  }\r
\r
  .xs-datasheet-hero__media {\r
    flex-basis: 72px;\r
    width: 72px;\r
    height: 72px;\r
  }\r
\r
  .xs-datasheet-hero__title {\r
    font-size: 20px;\r
    line-height: 28px;\r
  }\r
\r
  .xs-datasheet-hero__meta {\r
    grid-template-columns: repeat(auto-fit, minmax(120px, 1fr));\r
  }\r
\r
  .xs-datasheet-tablecard__head {\r
    padding: 16px;\r
  }\r
}\r
`;

// plugins/xiaosu-workbench/client/src/main.jsx
var inject = ["slots"];
var MAIN_SLOT_SPEC = JSON.parse('{"name":"main","key":"xiaosu","label":"小塑 AI"}');
var PANEL_SLOT_SPEC = JSON.parse('{"name":"sidebar.panellist","id":"xiaosu","order":30,"label":"小塑 AI"}');
function apply(ctx) {
  ctx.slots.inject(
    "main",
    () => ctx.slots.register(MAIN_SLOT_SPEC, Workbench)
  );
  ctx.slots.inject(
    "sidebar.panellist",
    () => ctx.slots.register(PANEL_SLOT_SPEC, PanelIcon)
  );
}
function Workbench() {
  return h(App, { tokenCss, css: styles_default });
}
function PanelIcon(props) {
  const size = props && props.size ? props.size : 20;
  return h(Icon, { size });
}
var main_default = { inject, apply };

    return module.exports;
  },
});
