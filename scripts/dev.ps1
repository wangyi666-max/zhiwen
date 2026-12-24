param(
    [int]$FrontendPort = 5173,
    [switch]$NoInstall
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Root "backend"
$Frontend = Join-Path $Root "frontend"
$Py = Join-Path $Backend ".venv\Scripts\python.exe"

if (-not (Test-Path $Py)) {
    throw "未找到 backend\.venv，请先运行 .\scripts\start.ps1 完成初始化。"
}

$pm = $null
if (Get-Command pnpm -ErrorAction SilentlyContinue) { $pm = "pnpm" }
elseif (Get-Command npm -ErrorAction SilentlyContinue) { $pm = "npm" }
if (-not $pm) {
    throw "未找到 pnpm/npm，请先安装 Node.js 18+。"
}

Write-Host "[ZhiWen] 启动后端（热重载）: http://127.0.0.1:8000"
$backendCmd = "`$env:PYTHONUTF8='1'; Set-Location '$Backend'; & '$Py' -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload"
Start-Process powershell -ArgumentList "-NoExit", "-ExecutionPolicy", "Bypass", "-Command", $backendCmd

Push-Location $Frontend
try {
    if (-not $NoInstall -and -not (Test-Path (Join-Path $Frontend "node_modules"))) {
        Write-Host "[ZhiWen] 安装前端依赖（$pm）..."
        & $pm install
    }
    Write-Host "[ZhiWen] 启动前端（热更新）: http://127.0.0.1:$FrontendPort  （/api 代理到 8000）"
    & $pm run dev -- --port $FrontendPort
} finally {
    Pop-Location
}
