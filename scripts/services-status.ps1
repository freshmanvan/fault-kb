<#
.SYNOPSIS
    依赖连通性检查（对齐 v2.0：MVP 只依赖 PostgreSQL + API）。

.DESCRIPTION
    必需项：PostgreSQL 5432、API 8000（含 /healthz 与 /capabilities 实测）
    可选项：Caddy 8080、MinIO 9000、推理服务 8001/8002/8003
    深度项：若存在 .venv，用 psycopg 查表数量、alembic 版本、扩展、检索索引（凭 .env 连接）

    PowerShell 5.1 兼容；本文件必须保存为 UTF-8 with BOM。

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File scripts\services-status.ps1
    powershell -File scripts\services-status.ps1 -Quiet
#>
[CmdletBinding()]
param(
    [switch]$Quiet,
    [string]$ApiBase = "http://127.0.0.1:8000"
)

$ErrorActionPreference = "Continue"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$failures = New-Object System.Collections.ArrayList

function Write-Section([string]$title) {
    if ($Quiet) { return }
    Write-Host ""
    Write-Host ("=" * 66) -ForegroundColor DarkGray
    Write-Host "  $title" -ForegroundColor Cyan
    Write-Host ("=" * 66) -ForegroundColor DarkGray
}

function Test-Port([string]$hostName, [int]$port, [int]$timeoutMs = 1200) {
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $iar = $client.BeginConnect($hostName, $port, $null, $null)
        if (-not $iar.AsyncWaitHandle.WaitOne($timeoutMs)) { return $false }
        $client.EndConnect($iar)
        return $true
    }
    catch { return $false }
    finally { $client.Close() }
}

function Report-Port([string]$name, [int]$port, [bool]$required) {
    $ok = Test-Port -hostName "127.0.0.1" -port $port
    if ($ok) {
        if (-not $Quiet) { Write-Host ("  [UP  ] {0,-14} :{1}" -f $name, $port) -ForegroundColor Green }
    }
    elseif ($required) {
        if (-not $Quiet) { Write-Host ("  [DOWN] {0,-14} :{1}  <== required" -f $name, $port) -ForegroundColor Red }
        [void]$failures.Add("$name :$port")
    }
    else {
        if (-not $Quiet) { Write-Host ("  [----] {0,-14} :{1}  (optional)" -f $name, $port) -ForegroundColor DarkGray }
    }
    return $ok
}

# ---------------------------------------------------------------- 端口
Write-Section "ports"
$pgUp = Report-Port "PostgreSQL" 5432 $true
$apiUp = Report-Port "API(uvicorn)" 8000 $true
$caddyUp = Report-Port "Caddy" 8080 $false
Report-Port "MinIO" 9000 $false | Out-Null
Report-Port "infer-embed" 8001 $false | Out-Null
Report-Port "infer-rerank" 8002 $false | Out-Null
Report-Port "infer-ocr" 8003 $false | Out-Null

# ---------------------------------------------------------------- HTTP
Write-Section "http"
$healthBody = ""
if ($apiUp) {
    try {
        $healthBody = (Invoke-WebRequest -Uri "$ApiBase/api/v1/healthz" -UseBasicParsing -TimeoutSec 5).Content
        if (-not $Quiet) { Write-Host "  [OK  ] GET /api/v1/healthz" -ForegroundColor Green; Write-Host "         $healthBody" -ForegroundColor DarkGray }
    }
    catch {
        if (-not $Quiet) { Write-Host "  [FAIL] GET /api/v1/healthz -> $($_.Exception.Message)" -ForegroundColor Red }
        [void]$failures.Add("/healthz")
    }

    try {
        $capBytes = (New-Object System.Net.WebClient).DownloadData("$ApiBase/api/v1/capabilities")
        $capText = [System.Text.Encoding]::UTF8.GetString($capBytes)
        if (-not $Quiet) {
            Write-Host "  [OK  ] GET /api/v1/capabilities" -ForegroundColor Green
            Write-Host "         $capText" -ForegroundColor DarkGray
        }
    }
    catch {
        if (-not $Quiet) { Write-Host "  [FAIL] GET /api/v1/capabilities -> $($_.Exception.Message)" -ForegroundColor Red }
        [void]$failures.Add("/capabilities")
    }
}
else {
    if (-not $Quiet) { Write-Host "  [skip] API 未启动" -ForegroundColor DarkGray }
}

if ($caddyUp -and $apiUp -and $healthBody) {
    try {
        $viaCaddy = (Invoke-WebRequest -Uri "http://127.0.0.1:8080/api/v1/healthz" -UseBasicParsing -TimeoutSec 5).Content
        if ($viaCaddy.Trim() -eq $healthBody.Trim()) {
            if (-not $Quiet) { Write-Host "  [OK  ] Caddy 与直连返回一致" -ForegroundColor Green }
        }
        else {
            if (-not $Quiet) { Write-Host "  [WARN] Caddy 与直连不一致，检查 Caddyfile 的 handle /api/*" -ForegroundColor Yellow }
        }
    }
    catch {
        if (-not $Quiet) { Write-Host "  [WARN] 经 Caddy 访问失败：$($_.Exception.Message)" -ForegroundColor Yellow }
    }
}

# ---------------------------------------------------------------- 数据库深度检查
Write-Section "database"
$py = Join-Path $RepoRoot ".venv\Scripts\python.exe"
if ((Test-Path $py) -and $pgUp) {
    $probe = @'
import sys
try:
    import psycopg
    from app.core.config import settings
except Exception as exc:
    print('  [skip] ' + str(exc))
    sys.exit(0)
url = settings.database_url.replace('postgresql+psycopg://', 'postgresql://')
try:
    with psycopg.connect(url, connect_timeout=5) as conn, conn.cursor() as cur:
        cur.execute("select count(*) from information_schema.tables where table_schema='public' and table_name<>'alembic_version'")
        print('  [OK  ] public tables = %s' % cur.fetchone()[0])
        cur.execute('select version_num from alembic_version')
        row = cur.fetchone()
        print('  [OK  ] alembic version = %s' % (row[0] if row else '<none>'))
        cur.execute('select extname from pg_extension order by 1')
        print('  [OK  ] extensions = ' + ','.join(r[0] for r in cur.fetchall()))
        cur.execute("select count(*) from pg_indexes where tablename='document_chunk' and indexname like 'idx_document_chunk_%'")
        print('  [OK  ] chunk retrieval indexes = %s' % cur.fetchone()[0])
except Exception as exc:
    print('  [FAIL] ' + str(exc))
    sys.exit(1)
'@
    Push-Location (Join-Path $RepoRoot "services\api")
    try {
        # 用 stdin 传入代码（`python -` ），避免 PowerShell 向原生进程传参时剥掉双引号
        if ($Quiet) {
            ($probe | & $py - 2>&1) | Where-Object { $_ -match 'FAIL|skip' } | ForEach-Object { Write-Host $_ }
        }
        else {
            ($probe | & $py - 2>&1) | ForEach-Object { Write-Host $_ }
        }
        if ($LASTEXITCODE -ne 0) { [void]$failures.Add("db probe") }
    }
    finally { Pop-Location }
}
else {
    if (-not $Quiet) { Write-Host "  [skip] 未找到 .venv 或 PG 未启动" -ForegroundColor DarkGray }
}

# ---------------------------------------------------------------- 汇总
Write-Section "summary"
if ($failures.Count -eq 0) {
    Write-Host "required dependencies are up" -ForegroundColor Green
    exit 0
}
Write-Host "not ready:" -ForegroundColor Red
foreach ($f in $failures) { Write-Host "  - $f" -ForegroundColor Red }
exit 1
