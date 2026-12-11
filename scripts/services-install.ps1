<#
.SYNOPSIS
    把本系统注册成 Windows 开机自启服务（I0-7），支持两种后端。

.DESCRIPTION
    目标：整机重启后 PG / API / Caddy / MinIO 全部自动恢复，不需要人登录。

    两种后端：
      nssm        推荐。需要 nssm.exe（单文件，从 nssm.cc 下载后放 D:\kb-svc\nssm\nssm.exe）。
                  优点：崩溃自动重启、日志重定向、退出码管理。
      scheduled    零下载兜底。用 Windows 计划任务，开机触发、以 SYSTEM 运行、不依赖登录。
                  缺点：没有服务恢复策略，管理面板里不如服务直观。

    PostgreSQL 已经是系统服务（安装包自带 postgresql-x64-16），本脚本只做检查+设为自动，
    不重复注册。

.PARAMETER Backend
    nssm | scheduled | auto（默认 auto：有 nssm 用 nssm，否则 scheduled）

.PARAMETER Action
    install（默认）| uninstall | status | dryrun

.EXAMPLE
    powershell -File scripts\services-install.ps1 -Action dryrun
    powershell -File scripts\services-install.ps1 -Backend nssm -Action install      # 需管理员
    powershell -File scripts\services-install.ps1 -Action status
#>
[CmdletBinding()]
param(
    [ValidateSet('auto', 'nssm', 'scheduled')]
    [string]$Backend = 'auto',

    [ValidateSet('install', 'uninstall', 'status', 'dryrun')]
    [string]$Action = 'install',

    [string]$RepoRoot = '',
    [string]$SvcRoot = 'D:\kb-svc',
    [string]$DataRoot = 'D:\kb-data',
    [string]$NssmExe = '',
    [string]$CaddyExe = '',
    [string]$MinioExe = 'D:\MinIO\bin\minio.exe',
    [string]$MinioData = 'D:\MinIO\data',
    [string]$PythonExe = '',
    [int]$ApiPort = 8000,
    [int]$MinioPort = 9000,
    [int]$MinioConsolePort = 9001,
    [int]$CaddyPort = 8080
)

$ErrorActionPreference = 'Stop'

if (-not $RepoRoot) { $RepoRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path) }
if (-not $PythonExe) { $PythonExe = Join-Path $RepoRoot '.venv\Scripts\python.exe' }
if (-not $NssmExe) { $NssmExe = Join-Path $SvcRoot 'nssm\nssm.exe' }
if (-not $CaddyExe) { $CaddyExe = Join-Path $SvcRoot 'caddy\caddy.exe' }

function Write-Step($m) { Write-Host "==> $m" -ForegroundColor Cyan }
function Write-Ok($m) { Write-Host "[OK] $m" -ForegroundColor Green }
function Write-Warn2($m) { Write-Host "[WARN] $m" -ForegroundColor Yellow }
function Write-Dry($m) { Write-Host "  [dryrun] $m" -ForegroundColor DarkGray }

$apiArgs = "-m uvicorn app.main:app --host 127.0.0.1 --port $ApiPort --app-dir `"$RepoRoot\services\api`""
$minioArgs = "server `"$MinioData`" --address `":$MinioPort`" --console-address `":$MinioConsolePort`""
$caddyArgs = "run --config `"$RepoRoot\deploy\Caddyfile`" --adapter caddyfile"

$services = @(
    [pscustomobject]@{
        Name = 'kb-api'; Exe = $PythonExe; Args = $apiArgs; Dir = $RepoRoot
        Desc = 'Fault-KB API (uvicorn)'; Deps = @('postgresql-x64-16')
        Env = @{ KB_APP_ENV = 'prod'; KB_SERVE_STATIC = 'false' }
    }
    [pscustomobject]@{
        Name = 'kb-minio'; Exe = $MinioExe; Args = $minioArgs; Dir = Split-Path -Parent $MinioExe
        Desc = 'Fault-KB MinIO object storage'; Deps = @()
        Env = @{}   # 账号密码由 KB_S3_*/.env 决定，服务这里不再重复；若用环境变量注入见 README
    }
    [pscustomobject]@{
        Name = 'kb-caddy'; Exe = $CaddyExe; Args = $caddyArgs; Dir = $RepoRoot
        Desc = 'Fault-KB Caddy reverse proxy'; Deps = @('kb-api')
        Env = @{ KB_STATIC_ROOT = "$RepoRoot\apps\dist" }
    }
)

function Resolve-Backend {
    $effective = $Backend
    if ($Backend -eq 'auto') {
        $effective = if (Test-Path $NssmExe) { 'nssm' } else { 'scheduled' }
    }
    return $effective
}

function Show-Plan($effective) {
    Write-Step "后端选择：$effective"
    Write-Host "  PostgreSQL：已由安装包注册为 postgresql-x64-16（本脚本只设为自动启动）"
    foreach ($s in $services) {
        $exists = Test-Path $s.Exe
        $flag = if ($exists) { 'OK  ' } else { 'MISS' }
        Write-Host ("  [{0}] {1,-9} {2}" -f $flag, $s.Name, $s.Exe)
        Write-Host ("           args: {0}" -f $s.Args)
    }
    Write-Host ''
    Write-Host '  若显示 MISS：先补齐对应程序（nssm / caddy / minio / .venv）再 install。' -ForegroundColor Yellow
}

function Test-Admin {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($identity)
    return $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Invoke-Nssm($effective) {
    foreach ($s in $services) {
        Write-Step "$($s.Name)（nssm）"
        if (-not (Test-Path $s.Exe)) { Write-Warn2 "跳过：缺 $($s.Exe)"; continue }
        & $NssmExe install $s.Name $s.Exe $s.Args
        & $NssmExe set $s.Name AppDirectory $s.Dir
        & $NssmExe set $s.Name DisplayName $s.Desc
        & $NssmExe set $s.Name Start SERVICE_AUTO_START
        & $NssmExe set $s.Name AppStdout (Join-Path $DataRoot "logs\$($s.Name).out.log")
        & $NssmExe set $s.Name AppStderr (Join-Path $DataRoot "logs\$($s.Name).err.log")
        & $NssmExe set $s.Name AppRotateFiles 1
        & $NssmExe set $s.Name AppRotateOnline 1
        & $NssmExe set $s.Name AppRotateBytes 10485760
        & $NssmExe set $s.Name AppExit Default Restart
        & $NssmExe set $s.Name AppRestartDelay 5000
        foreach ($dep in $s.Deps) { & $NssmExe set $s.Name DependOnService $dep | Out-Null }
        if ($s.Env.Count -gt 0) {
            $pairs = @()
            foreach ($k in $s.Env.Keys) { $pairs += "$k=$($s.Env[$k])" }
            & $NssmExe set $s.Name AppEnvironmentExtra @pairs
        }
        Write-Ok "已注册 $($s.Name)"
    }
    & $NssmExe set postgresql-x64-16 Start SERVICE_AUTO_START 2>$null | Out-Null
    Write-Step 'PostgreSQL 启动类型'
    Get-Service postgresql-x64-16 | ForEach-Object { Write-Ok "$($_.Name) = $($_.StartType) / $($_.Status)" }
}

function Invoke-Scheduled($effective) {
    Write-Warn2 '使用计划任务后端：开机触发、以 SYSTEM 运行（无服务恢复策略）'
    $actions = @{
        'kb-api'   = @{ Exe = $PythonExe; Args = $apiArgs; Dir = $RepoRoot; Deps = 'postgresql-x64-16' }
        'kb-minio' = @{ Exe = $MinioExe; Args = $minioArgs; Dir = (Split-Path -Parent $MinioExe); Deps = '' }
        'kb-caddy' = @{ Exe = $CaddyExe; Args = $caddyArgs; Dir = $RepoRoot; Deps = '' }
    }
    foreach ($name in $actions.Keys) {
        $cfg = $actions[$name]
        if (-not (Test-Path $cfg.Exe)) { Write-Warn2 "跳过 $name：缺 $($cfg.Exe)"; continue }
        $action = New-ScheduledTaskAction -Execute $cfg.Exe -Argument $cfg.Args -WorkingDirectory $cfg.Dir
        $trigger = New-ScheduledTaskTrigger -AtStartup
        $principal = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
        $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
            -StartWhenAvailable -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) `
            -MultipleInstances IgnoreNew
        Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Principal $principal `
            -Settings $settings -Description "Fault-KB $name" -Force | Out-Null
        Write-Ok "已注册计划任务 $name"
    }
    Write-Host ''
    Write-Warn2 '计划任务不继承 shell 环境变量：MinIO 账号密码必须写进“系统环境变量”，否则重启后起不来。'
    Write-Host '  以管理员身份执行（把 <密码> 换掉）：' -ForegroundColor Yellow
    Write-Host '  [Environment]::SetEnvironmentVariable("MINIO_ROOT_USER","admin","Machine")'
    Write-Host '  [Environment]::SetEnvironmentVariable("MINIO_ROOT_PASSWORD","<密码>","Machine")'
    Write-Host '  API 侧配置来自 services\api\.env，不需要系统环境变量。'
}

function Invoke-Uninstall {
    $effective = Resolve-Backend
    foreach ($s in $services) {
        if (Get-Service -Name $s.Name -ErrorAction SilentlyContinue) {
            if (Test-Path $NssmExe) { & $NssmExe stop $s.Name confirm; & $NssmExe remove $s.Name confirm }
            else { Stop-Service $s.Name -Force -ErrorAction SilentlyContinue; sc.exe delete $s.Name | Out-Null }
            Write-Ok "已移除服务 $($s.Name)"
        }
        if (Get-ScheduledTask -TaskName $s.Name -ErrorAction SilentlyContinue) {
            Unregister-ScheduledTask -TaskName $s.Name -Confirm:$false
            Write-Ok "已移除计划任务 $($s.Name)"
        }
    }
}

function Invoke-Status {
    Write-Step 'PostgreSQL'
    Get-Service postgresql-x64-16 -ErrorAction SilentlyContinue |
        ForEach-Object { Write-Ok "$($_.Name) = $($_.Status) / $($_.StartType)" }
    Write-Step '本系统组件'
    foreach ($s in $services) {
        $svc = Get-Service -Name $s.Name -ErrorAction SilentlyContinue
        $task = Get-ScheduledTask -TaskName $s.Name -ErrorAction SilentlyContinue
        if ($svc) {
            Write-Ok "服务 $($s.Name) = $($svc.Status) / $($svc.StartType)"
        } elseif ($task) {
            Write-Ok "计划任务 $($s.Name) = $($task.State)"
        } else {
            Write-Warn2 "$($s.Name) 未注册"
        }
    }
    Write-Step '端口连通性'
    foreach ($port in @($ApiPort, $MinioPort, $CaddyPort)) {
        $conn = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
        if ($conn) { Write-Ok "port $port LISTENING" } else { Write-Warn2 "port $port 未监听" }
    }
}

$effective = Resolve-Backend
switch ($Action) {
    'dryrun' { Show-Plan $effective }
    'status' { Invoke-Status }
    'uninstall' {
        if (-not (Test-Admin)) { throw '卸载服务需要管理员权限：请在“以管理员身份运行”的 PowerShell 里执行' }
        Invoke-Uninstall
    }
    'install' {
        Show-Plan $effective
        if (-not (Test-Admin)) {
            Write-Warn2 '注册服务需要管理员权限。请用“以管理员身份运行”的 PowerShell 重跑本脚本。'
            Write-Host '  或者先看一遍将要执行的命令：-Action dryrun' -ForegroundColor Yellow
            exit 3
        }
        if ($effective -eq 'nssm') { Invoke-Nssm $effective } else { Invoke-Scheduled $effective }
        Write-Host ''
        Write-Host '下一步：重启整机，然后 -Action status 验证四个组件都自动起来。' -ForegroundColor Yellow
    }
}
