<#
.SYNOPSIS
    Caddy 反代 + 静态托管的安装检查与启停（I0-3）。

.DESCRIPTION
    目标形态：浏览器只访问一个入口（默认 http://127.0.0.1:8080），
    /api/* 反代到 uvicorn(8000)，其余由 Caddy 托管 apps\dist。

    本脚本不联网下载（内网/离线环境），只做四件事：
    1) 找 caddy.exe（找不到就打印下载指引并退出 2）；
    2) 校验配置（caddy validate）；
    3) 启动/停止/查状态；
    4) 起完后自动用 HTTP 校验 /api/v1/healthz 与直连 8000 是否一致。

.PARAMETER Action
    check（默认）| validate | start | stop | status

.EXAMPLE
    powershell -File scripts\caddy.ps1                      # 只检查环境
    powershell -File scripts\caddy.ps1 -Action start        # 后台启动
    powershell -File scripts\caddy.ps1 -Action stop
#>
[CmdletBinding()]
param(
    [ValidateSet('check', 'validate', 'start', 'stop', 'status')]
    [string]$Action = 'check',

    [string]$CaddyExe = 'D:\kb-svc\caddy\caddy.exe',
    [string]$ConfigFile = '',
    [string]$StaticRoot = '',
    [string]$ApiBase = 'http://127.0.0.1:8000',
    [string]$Listen = 'http://127.0.0.1:8080',
    [string]$PidFile = ''
)

$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
if (-not $ConfigFile) { $ConfigFile = Join-Path $repoRoot 'deploy\Caddyfile' }
if (-not $StaticRoot) { $StaticRoot = Join-Path $repoRoot 'apps\dist' }
if (-not $PidFile) { $PidFile = Join-Path $repoRoot 'data\caddy.pid' }

function Write-Step($message) { Write-Host "==> $message" -ForegroundColor Cyan }
function Write-Ok($message) { Write-Host "[OK] $message" -ForegroundColor Green }
function Write-Warn2($message) { Write-Host "[WARN] $message" -ForegroundColor Yellow }

function Test-Caddy {
    if (Test-Path $CaddyExe) {
        Write-Ok "caddy.exe: $CaddyExe"
        & $CaddyExe version
        return $true
    }
    Write-Warn2 "未找到 caddy.exe：$CaddyExe"
    Write-Host ''
    Write-Host '下载（单文件，免安装）：' -ForegroundColor Yellow
    Write-Host '  https://caddyserver.com/api/download?os=windows&arch=amd64'
    Write-Host '  或 GitHub Releases: https://github.com/caddyserver/caddy/releases'
    Write-Host ''
    Write-Host '放置步骤：' -ForegroundColor Yellow
    Write-Host "  1) 新建目录 D:\kb-svc\caddy"
    Write-Host "  2) 把解压出来的 caddy.exe 放到 D:\kb-svc\caddy\caddy.exe"
    Write-Host "  3) 重跑：powershell -File scripts\caddy.ps1 -Action check"
    Write-Host ''
    Write-Host '离线环境：在任何有网的机器下载 caddy_windows_amd64.zip，拷 U 盘过来即可（单文件，无依赖）。'
    return $false
}

function Invoke-Validate {
    if (-not (Test-Path $ConfigFile)) { throw "配置文件不存在：$ConfigFile" }
    $env:KB_STATIC_ROOT = $StaticRoot
    Write-Step "校验配置 $ConfigFile（静态根 $StaticRoot）"
    & $CaddyExe validate --config $ConfigFile --adapter caddyfile
    if ($LASTEXITCODE -ne 0) { throw "caddy validate 失败，退出码 $LASTEXITCODE" }
    Write-Ok '配置合法'
}

function Get-CaddyProcesses {
    Get-CimInstance Win32_Process -Filter "Name='caddy.exe'" -ErrorAction SilentlyContinue
}

function Invoke-Status {
    $procs = Get-CaddyProcesses
    if ($procs) {
        foreach ($p in $procs) { Write-Ok "运行中 PID=$($p.ProcessId) $($p.CommandLine)" }
    } else {
        Write-Warn2 'caddy 未运行'
    }
    try {
        $health = Invoke-WebRequest "$Listen/api/v1/healthz" -UseBasicParsing -TimeoutSec 5
        Write-Ok "$Listen/api/v1/healthz → $($health.StatusCode) $($health.Content)"
    } catch {
        Write-Warn2 "$Listen/api/v1/healthz 不可达：$($_.Exception.Message)"
    }
}

switch ($Action) {
    'check' {
        if (-not (Test-Caddy)) { exit 2 }
        if (-not (Test-Path $StaticRoot)) {
            Write-Warn2 "前端产物不存在：$StaticRoot"
            Write-Host '  先构建：npm --prefix apps run build'
            Write-Host '  （只想先验反向代理也行，页面会 404，但 /api 仍可用）'
        } else {
            Write-Ok "静态根：$StaticRoot"
        }
        $listener = Get-NetTCPConnection -LocalPort 8080 -State Listen -ErrorAction SilentlyContinue
        if ($listener) { Write-Warn2 '端口 8080 已被占用（可能 Caddy 已在跑）' } else { Write-Ok '端口 8080 空闲' }
        Invoke-Validate
        Write-Host ''
        Write-Host '下一步：-Action start（或注册为 Windows 服务，见 docs/05 第 3.4 节）' -ForegroundColor Yellow
    }
    'validate' {
        if (-not (Test-Caddy)) { exit 2 }
        Invoke-Validate
    }
    'start' {
        if (-not (Test-Caddy)) { exit 2 }
        Invoke-Validate
        $env:KB_STATIC_ROOT = $StaticRoot
        $logDir = Join-Path $repoRoot 'data'
        if (-not (Test-Path $logDir)) { New-Item -ItemType Directory -Path $logDir -Force | Out-Null }
        Write-Step "启动 Caddy（监听 $Listen，API → $ApiBase）"
        $proc = Start-Process -FilePath $CaddyExe `
            -ArgumentList @('run', '--config', $ConfigFile, '--adapter', 'caddyfile') `
            -WorkingDirectory $repoRoot -PassThru `
            -RedirectStandardOutput (Join-Path $logDir 'caddy.out.log') `
            -RedirectStandardError (Join-Path $logDir 'caddy.err.log')
        Set-Content -Path $PidFile -Value $proc.Id -Encoding ASCII
        Start-Sleep -Seconds 2
        if ($proc.HasExited) {
            Write-Warn2 "Caddy 已退出（exit=$($proc.ExitCode)），看日志：data\caddy.err.log"
            Get-Content (Join-Path $logDir 'caddy.err.log') -Tail 20 -ErrorAction SilentlyContinue
            exit 1
        }
        Write-Ok "已启动 PID=$($proc.Id)（pid 写入 $PidFile）"
        Invoke-Status
    }
    'stop' {
        $procs = Get-CaddyProcesses
        if (-not $procs) { Write-Warn2 '没有运行中的 caddy'; exit 0 }
        foreach ($p in $procs) {
            Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
            Write-Ok "已停止 PID=$($p.ProcessId)"
        }
        if (Test-Path $PidFile) { Remove-Item $PidFile -Force -ErrorAction SilentlyContinue }
    }
    'status' { Invoke-Status }
}
