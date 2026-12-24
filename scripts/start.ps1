param(
    [int]$Port = 8000,
    [switch]$NoBrowser,
    [switch]$Rebuild
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Root "backend"
$Frontend = Join-Path $Root "frontend"
$Venv = Join-Path $Backend ".venv"
$Py = Join-Path $Venv "Scripts\python.exe"

Write-Host "[ZhiWen] 项目目录: $Root"

if (-not (Test-Path $Py)) {
    Write-Host "[ZhiWen] 未找到虚拟环境，正在创建 backend\.venv ..."
    $base = Get-Command python -ErrorAction SilentlyContinue
    if (-not $base) {
        throw "未找到 Python，请先安装 Python 3.11+ 并加入 PATH。"
    }
    & python -m venv $Venv
    & $Py -m pip install --upgrade pip
    & $Py -m pip install -r (Join-Path $Backend "requirements.txt")
}

& $Py -c "import fastapi, uvicorn, sqlglot, httpx, sqlalchemy" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "[ZhiWen] 正在安装后端依赖 ..."
    & $Py -m pip install -r (Join-Path $Backend "requirements.txt")
}

$Dist = Join-Path $Frontend "dist\index.html"
if ($Rebuild -or -not (Test-Path $Dist)) {
    if (Test-Path (Join-Path $Frontend "package.json")) {
        $pm = $null
        if (Get-Command pnpm -ErrorAction SilentlyContinue) { $pm = "pnpm" }
        elseif (Get-Command npm -ErrorAction SilentlyContinue) { $pm = "npm" }
        if ($pm) {
            Write-Host "[ZhiWen] 正在构建前端（$pm）..."
            Push-Location $Frontend
            try {
                if (-not (Test-Path (Join-Path $Frontend "node_modules"))) { & $pm install }
                & $pm run build
            } finally {
                Pop-Location
            }
        } else {
            Write-Warning "未找到 pnpm/npm，且 frontend\dist 不存在：仅启动 API（无前端页面）。"
        }
    }
}

$env:PYTHONUTF8 = "1"
$url = "http://127.0.0.1:$Port"
Write-Host "[ZhiWen] 启动服务: $url  （Ctrl+C 停止）"
if (-not $NoBrowser) {
    Start-Job -ScriptBlock {
        param($u)
        Start-Sleep -Seconds 2
        Start-Process $u
    } -ArgumentList $url | Out-Null
}

Push-Location $Backend
try {
    & $Py -m uvicorn app.main:app --host 127.0.0.1 --port $Port
} finally {
    Pop-Location
}
