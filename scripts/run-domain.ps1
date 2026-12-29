# 启动小塑 AI 领域服务（本地演示模式，SQLite + 本地对象目录）。
# 用法：powershell -NoProfile -ExecutionPolicy Bypass -File scripts/run-domain.ps1（PowerShell 7 且策略允许时可用 pwsh -File）
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$venv = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $venv)) {
  Write-Host "创建虚拟环境并安装依赖..."
  & python -m venv (Join-Path $root ".venv")
  & $venv -m pip install --upgrade pip
  & $venv -m pip install -r (Join-Path $root "services\domain\requirements.txt")
}
$env:PYTHONPATH = Join-Path $root "services\domain"
if (-not $env:XIAOSU_ENV) { $env:XIAOSU_ENV = "development" }
if (-not $env:XIAOSU_DATA_DIR) { $env:XIAOSU_DATA_DIR = Join-Path $root "data\runtime" }
if (-not $env:XIAOSU_SEED_DEMO) { $env:XIAOSU_SEED_DEMO = "1" }
if (-not $env:XIAOSU_DEMO_AUTH) { $env:XIAOSU_DEMO_AUTH = "1" }
if (-not $env:XIAOSU_DEMO_MODE) { $env:XIAOSU_DEMO_MODE = "1" }
Set-Location (Join-Path $root "services\domain")
& $venv -m uvicorn app.main:app --host 127.0.0.1 --port 8787
