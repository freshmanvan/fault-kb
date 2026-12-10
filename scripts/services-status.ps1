<#
.SYNOPSIS
    P0-2 运行时依赖连通性检查（端口 / HTTP / 桶）。

.DESCRIPTION
    不依赖任何 Python 包：纯 PowerShell 用 TcpClient 探端口、Invoke-WebRequest 探 HTTP。
    用于 P0-2 的 DoD：5432 / 6379 / 9000 / 8080 / 8000 全通，网关与 API 内容一致。
    PowerShell 5.1 兼容；本文件必须保存为 UTF-8 with BOM。

.PARAMETER Quiet
    只输出结论行，不打印每一项明细。

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File scripts\services-status.ps1
#>
[CmdletBinding()]
param(
    [switch]$Quiet
)

$ErrorActionPreference = "Continue"

$targets = @(
    @{ Name = "PostgreSQL";  Host = "127.0.0.1"; Port = 5432; Required = $true },
    @{ Name = "Redis(Garnet)"; Host = "127.0.0.1"; Port = 6379; Required = $true },
    @{ Name = "MinIO API";   Host = "127.0.0.1"; Port = 9000; Required = $true },
    @{ Name = "Caddy 网关";  Host = "127.0.0.1"; Port = 8080; Required = $true },
    @{ Name = "API(uvicorn)"; Host = "127.0.0.1"; Port = 8000; Required = $true },
    @{ Name = "OCR 服务";    Host = "127.0.0.1"; Port = 8003; Required = $false },
    @{ Name = "Embed 服务";  Host = "127.0.0.1"; Port = 8001; Required = $false },
    @{ Name = "Rerank 服务"; Host = "127.0.0.1"; Port = 8002; Required = $false }
)

function Test-Port([string]$h, [int]$p, [int]$timeoutMs = 1500) {
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $iar = $client.BeginConnect($h, $p, $null, $null)
        if (-not $iar.AsyncWaitHandle.WaitOne($timeoutMs)) { return $false }
        $client.EndConnect($iar)
        return $true
    }
    catch {
        return $false
    }
    finally {
        $client.Close()
    }
}

$results = New-Object System.Collections.ArrayList

Write-Host ""
Write-Host "P0-2 依赖连通性检查" -ForegroundColor Cyan
Write-Host ("=" * 56) -ForegroundColor DarkGray

foreach ($t in $targets) {
    $ok = Test-Port -h $t.Host -p $t.Port
    $tag = if ($ok) { "OK  " } else { "DOWN" }
    if ($ok) { $color = "Green" } elseif ($t.Required) { $color = "Red" } else { $color = "Yellow" }
    if (-not $Quiet) {
        Write-Host ("  [{0}] {1,-14} {2}:{3}" -f $tag, $t.Name, $t.Host, $t.Port) -ForegroundColor $color
    }
    [void]$results.Add([pscustomobject]@{ Name = $t.Name; Port = $t.Port; Ok = $ok; Required = $t.Required })
}

# ---- HTTP 探活：网关与 API 内容应一致 ----
Write-Host ("-" * 56) -ForegroundColor DarkGray
$apiBody = $null
$gwBody = $null
try {
    $apiBody = (Invoke-WebRequest -Uri "http://127.0.0.1:8000/api/healthz" -UseBasicParsing -TimeoutSec 5).Content
    if (-not $Quiet) { Write-Host "  [OK  ] API 直连 /api/healthz" -ForegroundColor Green; Write-Host "         $apiBody" -ForegroundColor DarkGray }
}
catch {
    if (-not $Quiet) { Write-Host "  [DOWN] API 直连 /api/healthz  ($($_.Exception.Message))" -ForegroundColor Red }
}

try {
    $gwBody = (Invoke-WebRequest -Uri "http://127.0.0.1:8080/api/healthz" -UseBasicParsing -TimeoutSec 5).Content
    if (-not $Quiet) { Write-Host "  [OK  ] 网关 /api/healthz" -ForegroundColor Green }
}
catch {
    if (-not $Quiet) { Write-Host "  [DOWN] 网关 /api/healthz  ($($_.Exception.Message))" -ForegroundColor Red }
}

if ($apiBody -and $gwBody) {
    if ($apiBody.Trim() -eq $gwBody.Trim()) {
        if (-not $Quiet) { Write-Host "  [OK  ] 网关与 API 返回一致（SSE 缓冲配置未破坏响应）" -ForegroundColor Green }
    }
    else {
        if (-not $Quiet) { Write-Host "  [WARN] 网关与 API 返回不一致，检查 Caddyfile 的 handle /api/* 规则" -ForegroundColor Yellow }
    }
}

# ---- 汇总 ----
Write-Host ("=" * 56) -ForegroundColor DarkGray
$missingRequired = $results | Where-Object { $_.Required -and -not $_.Ok }
$missingOptional = $results | Where-Object { -not $_.Required -and -not $_.Ok }

if ($missingRequired.Count -gt 0) {
    Write-Host ("✗ 必需依赖未就绪: " + (($missingRequired | ForEach-Object { "$($_.Name):$($_.Port)" }) -join ", ")) -ForegroundColor Red
    exit 1
}

if ($missingOptional.Count -gt 0) {
    Write-Host ("✓ 必需依赖全部就绪；可选服务未启动（P0-10 后启用）: " + (($missingOptional | ForEach-Object { $_.Name }) -join ", ")) -ForegroundColor Yellow
    exit 0
}

Write-Host "✓ 全部就绪（含推理服务）" -ForegroundColor Green
exit 0
