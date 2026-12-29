#!/usr/bin/env node
/**
 * 本地 UI 验证夹具（非 DSH 宿主本身）。
 *
 * 用途：在没有可用的已登录 DSH 页面自动化通道时，把真实构建产物
 * plugins/xiaosu-workbench/client/client.js 挂载到浏览器中，并同源代理 /xiaosu
 * 到领域服务，用于验证 Client 运行时、API 对接与视觉布局。
 *
 * 注意：本夹具不替代 DSH 内真实页面走查；DSH Slot 注册已通过 cordis_inspect 验证。
 * 它仅模拟 ModuleLoader/React/Slot host 的最小契约，不修改生产插件。
 */
import http from 'node:http'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const BACKEND = process.env.XIAOSU_API_URL || 'http://127.0.0.1:8787'
const PORT = Number(process.env.XIAOSU_HARNESS_PORT || 8898)
const CLIENT = path.join(root, 'plugins', 'xiaosu-workbench', 'client', 'client.js')
const REACT = path.join(root, 'node_modules', 'react', 'umd', 'react.development.js')
const REACT_DOM = path.join(root, 'node_modules', 'react-dom', 'umd', 'react-dom.development.js')

const HTML = `<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>小塑 AI 工作台 · UI Harness</title>
<style>html,body,#root{margin:0;padding:0;height:100%;}#root{height:100vh;overflow:hidden;}</style>
<script>window.__ModuleLoader__={load:function(def){window.__xiaosuDef=def;}};</script>
</head>
<body>
<div id="root"></div>
<script src="/vendor/react.development.js"></script>
<script src="/vendor/react-dom.development.js"></script>
<script src="/client/client.js"></script>
<script src="/harness.js"></script>
</body>
</html>`

const HARNESS_JS = `
(function () {
  var def = window.__xiaosuDef;
  if (!def) { document.getElementById('root').innerText = 'client module did not load'; return; }
  var React = window.React;
  var ReactDOM = window.ReactDOM;
  var mod = { exports: {} };
  var exp = def.factory(function (name) {
    if (name === 'react') return React;
    throw new Error('unexpected require: ' + name);
  });
  var regs = [];
  var ctx = {
    slots: {
      inject: function (owner, cb) { cb(); },
      register: function (opts, Component) { regs.push({ opts: opts, Component: Component }); return function () {}; }
    },
    effect: function (fn) { return fn(); },
    get: function () { return undefined; }
  };
  exp.apply(ctx);
  var main = regs.find(function (r) { return r.opts && r.opts.name === 'main'; });
  var side = regs.find(function (r) { return r.opts && r.opts.name === 'sidebar.panellist'; });
  window.__xiaosuHarness = {
    id: def.id,
    main: main ? main.opts : null,
    sidebar: side ? side.opts : null,
    registrations: regs.map(function (r) { return r.opts; })
  };
  if (!main) { document.getElementById('root').innerText = 'main slot not registered'; return; }
  try {
    ReactDOM.createRoot(document.getElementById('root')).render(React.createElement(main.Component));
  } catch (err) {
    document.getElementById('root').innerText = 'render failed: ' + (err && err.message);
    throw err;
  }
})();
`

function send(res, status, contentType, body, extra = {}) {
  res.statusCode = status
  res.setHeader('content-type', contentType)
  for (const [k, v] of Object.entries(extra)) res.setHeader(k, v)
  res.end(body)
}

function readBody(req, limit = 60 * 1024 * 1024) {
  return new Promise((resolve, reject) => {
    const chunks = []
    let size = 0
    req.on('data', (c) => {
      size += c.length
      if (size > limit) { reject(new Error('PAYLOAD_TOO_LARGE')); req.destroy(); return }
      chunks.push(c)
    })
    req.on('end', () => resolve(Buffer.concat(chunks)))
    req.on('error', reject)
  })
}

const server = http.createServer(async (req, res) => {
  try {
    const url = new URL(req.url || '/', 'http://127.0.0.1')
    const p = url.pathname
    if (p === '/') return send(res, 200, 'text/html; charset=utf-8', HTML)
    if (p === '/favicon.ico') return send(res, 204, 'image/x-icon', '')
    if (p === '/harness.js') return send(res, 200, 'application/javascript; charset=utf-8', HARNESS_JS)
    if (p === '/client/client.js') return send(res, 200, 'application/javascript; charset=utf-8', fs.readFileSync(CLIENT))
    if (p === '/vendor/react.development.js') return send(res, 200, 'application/javascript; charset=utf-8', fs.readFileSync(REACT))
    if (p === '/vendor/react-dom.development.js') return send(res, 200, 'application/javascript; charset=utf-8', fs.readFileSync(REACT_DOM))
    if (p === '/xiaosu' || p.startsWith('/xiaosu/')) {
      let backendPath
      if (p === '/xiaosu/health') backendPath = '/healthz'
      else if (p === '/xiaosu/ready') backendPath = '/readyz'
      else if (p.startsWith('/xiaosu/api/v1/')) backendPath = p.slice('/xiaosu'.length)
      else return send(res, 404, 'application/problem+json; charset=utf-8', JSON.stringify({ code: 'NOT_FOUND', message: 'unknown proxy path' }))
      const method = (req.method || 'GET').toUpperCase()
      const body = method === 'GET' || method === 'HEAD' ? undefined : await readBody(req)
      const headers = {}
      for (const name of ['content-type', 'accept', 'idempotency-key', 'x-xiaosu-user', 'x-xiaosu-user-tenant', 'x-trace-id']) {
        const v = req.headers[name]
        if (v !== undefined) headers[name] = Array.isArray(v) ? v[0] : v
      }
      const upstream = await fetch(BACKEND + backendPath + url.search, { method, headers, body, signal: AbortSignal.timeout(120000) })
      const data = Buffer.from(await upstream.arrayBuffer())
      const respHeaders = {}
      for (const name of ['content-type', 'content-disposition', 'cache-control', 'x-trace-id', 'x-idempotent-replay']) {
        const v = upstream.headers.get(name)
        if (v !== null) respHeaders[name] = v
      }
      res.statusCode = upstream.status
      for (const [k, v] of Object.entries(respHeaders)) res.setHeader(k, v)
      res.end(data)
      return
    }
    return send(res, 404, 'text/plain; charset=utf-8', 'not found')
  } catch (err) {
    return send(res, 502, 'application/problem+json; charset=utf-8', JSON.stringify({ code: 'HARNESS_PROXY_ERROR', message: String(err && err.message || err) }))
  }
})

server.listen(PORT, '127.0.0.1', () => {
  console.log(`UI harness listening on http://127.0.0.1:${PORT} (backend ${BACKEND})`)
})
