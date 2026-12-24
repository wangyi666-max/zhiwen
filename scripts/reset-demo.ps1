param(
    [int]$Port = 8000,
    [switch]$NoStart
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Data = Join-Path $Root "data"

$conns = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
foreach ($c in $conns) {
    $procId = $c.OwningProcess
    $proc = Get-CimInstance Win32_Process -Filter "ProcessId = $procId" -ErrorAction SilentlyContinue
    $cmd = if ($proc) { [string]$proc.CommandLine } else { "" }
    if ($cmd -match "uvicorn" -and $cmd -match "app\.main:app") {
        Write-Host "[ZhiWen] 停止正在运行的服务（PID $procId）..."
        Stop-Process -Id $procId -Force -ErrorAction SilentlyContinue
    } else {
        Write-Warning "端口 $Port 被其他进程占用（PID $procId），未自动停止。请先手动停止后重试。"
        exit 1
    }
}
Start-Sleep -Milliseconds 600

foreach ($f in @("app.db", "app.db-wal", "app.db-shm", "demo_transport.db", "demo_retail.db")) {
    $p = Join-Path $Data $f
    if (Test-Path $p) {
        Remove-Item $p -Force
        Write-Host "[ZhiWen] 已删除 data\$f"
    }
}

Write-Host "[ZhiWen] 演示数据已重置：下次启动会自动重建演示库与内置配置包。"

if (-not $NoStart) {
    Write-Host "[ZhiWen] 正在重新启动服务 ..."
    Start-Process powershell -ArgumentList "-NoExit", "-ExecutionPolicy", "Bypass", "-File", "`"$PSScriptRoot\start.ps1`"", "-Port", "$Port"
}
