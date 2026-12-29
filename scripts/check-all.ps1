# 本地一键回归：令牌、后端测试、Client 构建与静态校验、OpenSpec 严格校验。
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$node = (Get-Command node -ErrorAction SilentlyContinue).Source
if (-not $node) { $node = "C:\Program Files\nodejs\node.exe" }
Write-Host "== design tokens =="
& $node scripts\check-tokens.mjs
Write-Host "== backend pytest =="
Push-Location (Join-Path $root "services\domain")
& (Join-Path $root ".venv\Scripts\python.exe") -m pytest -q
Pop-Location
Write-Host "== client build =="
& $node scripts\build-client.mjs
Write-Host "== client check =="
& $node scripts\check-client.mjs
Write-Host "== openspec =="
$openspec = (Get-Command openspec -ErrorAction SilentlyContinue).Source
if ($openspec) {
  & $openspec validate --all --strict --no-interactive
} else {
  $bin = "C:\Users\keeliu\AppData\Roaming\npm\node_modules\@fission-ai\openspec\bin\openspec.js"
  & $node $bin validate --all --strict --no-interactive
}
Write-Host "ALL CHECKS PASSED"
