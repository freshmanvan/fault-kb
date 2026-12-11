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

    PostgreSQL 已经是系统服务（安装包自带 postgresql-x64-16），本脚本只用 Set-Service
    把启动类型设为自动 —— 它不归 NSSM 管，`nssm set` 会报 "is not a valid NSSM service"。

.PARAMETER Backend
    nssm | scheduled | auto（默认 auto：有 nssm 用 nssm，否则 scheduled）

.PARAMETER Action
    install（默认）| uninstall | status | dryrun

.PARAMETER Force
    服务已存在时先 stop + remove 再重建（否则只做配置刷新）。

.EXAMPLE
    powershell -File scripts\services-install.ps1 -Action dryrun
    powershell -File scripts\services-install.ps1 -Action install -Start      # 需管理员
    powershell -File scripts\services-install.ps1 -Action status
#>
[CmdletBinding()]
param(
    [ValidateSet('auto', 'nssm', 'scheduled')]
    [string]$Backend = 'auto',

    [ValidateSet('install', 'uninstall', 'status', 'dryrun')]
    [string]$Action = 'install',

    [switch]$Force,
    [switch]$Start,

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
$script:Problems = @()

if (-not $RepoRoot) { $RepoRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path) }
if (-not $PythonExe) { $PythonExe = Join-Path $RepoRoot '.venv\Scripts\python.exe' }
if (-not $NssmExe) { $NssmExe = Join-Path $SvcRoot 'nssm\nssm.exe' }
if (-not $CaddyExe) { $CaddyExe = Join-Path $SvcRoot 'caddy\caddy.exe' }

$LogRoot = Join-Path $DataRoot 'logs'
$EnvFile = Join-Path $RepoRoot 'services\api\.env'
$StaticRoot = Join-Path $RepoRoot 'apps\dist'

function Write-Step($m) { Write-Host "==> $m" -ForegroundColor Cyan }
function Write-Ok($m) { Write-Host "[OK] $m" -ForegroundColor Green }
function Write-Warn2($m) { Write-Host "[WARN] $m" -ForegroundColor Yellow; $script:Problems += $m }
function Write-Err($m) { Write-Host "[FAIL] $m" -ForegroundColor Red; $script:Problems += $m }

# ---------- 读 .env（MinIO 凭据与 .env 保持单一来源，避免两处密码不一致） ----------
function Get-EnvValue([string]$Path, [string]$Key) {
    if (-not (Test-Path $Path)) { return '' }
    foreach ($line in Get-Content -Path $Path -Encoding UTF8) {
        $trimmed = $line.Trim()
        if (-not $trimmed -or $trimmed.StartsWith('#') -or -not $trimmed.Contains('=')) { continue }
        # 注意：String.Partition 是 .NET Core / PS7 才有，PS5.1 只能用 IndexOf + Substring
        $idx = $trimmed.IndexOf('=')
        $name = $trimmed.Substring(0, $idx).Trim()
        $value = $trimmed.Substring($idx + 1).Trim()
        if ($name -eq $Key) { return $value }
    }
    return ''
}

$minioUser = Get-EnvValue $EnvFile 'KB_S3_ACCESS_KEY'
$minioPass = Get-EnvValue $EnvFile 'KB_S3_SECRET_KEY'

$apiArgs = "-m uvicorn app.main:app --host 127.0.0.1 --port $ApiPort --app-dir `"$RepoRoot\services\api`""
$minioArgs = "server `"$MinioData`" --address `":$MinioPort`" --console-address `":$MinioConsolePort`""
$caddyArgs = "run --config `"$RepoRoot\deploy\Caddyfile`" --adapter caddyfile"

$services = @(
    [pscustomobject]@{
        Name = 'kb-api'; Exe = $PythonExe; Args = $apiArgs; Dir = $RepoRoot
        Desc = 'Fault-KB API (uvicorn)'; Deps = @('postgresql-x64-16')
        # 不硬编码 KB_APP_ENV：环境变量会覆盖 .env，dev 机器上设成 prod 会把占位接口关掉
        Env = @{}
    }
    [pscustomobject]@{
        Name = 'kb-minio'; Exe = $MinioExe; Args = $minioArgs; Dir = (Split-Path -Parent $MinioExe)
        Desc = 'Fault-KB MinIO object storage'; Deps = @()
        # 服务不继承 shell 环境变量，凭据必须显式注入，且与 .env 的 KB_S3_* 一致
        Env = @{ MINIO_ROOT_USER = $minioUser; MINIO_ROOT_PASSWORD = $minioPass }
    }
    [pscustomobject]@{
        Name = 'kb-caddy'; Exe = $CaddyExe; Args = $caddyArgs; Dir = $RepoRoot
        Desc = 'Fault-KB Caddy reverse proxy'; Deps = @('kb-api')
        Env = @{ KB_STATIC_ROOT = $StaticRoot }
    }
)

function Resolve-Backend {
    $backend = $Backend
    if ($Backend -eq 'auto') {
        $backend = if (Test-Path $NssmExe) { 'nssm' } else { 'scheduled' }
    }
    return $backend
}

function Show-Plan($effective) {
    Write-Step "后端选择：$effective"
    Write-Host '  PostgreSQL：原生服务 postgresql-x64-16（本脚本只用 Set-Service 设为自动，不走 NSSM）'
    foreach ($s in $services) {
        $exeOk = Test-Path $s.Exe
        $svc = Get-Service -Name $s.Name -ErrorAction SilentlyContinue
        $state = if ($svc) { "已存在/$($svc.Status)" } else { '未注册' }
        $flag = if ($exeOk) { 'OK  ' } else { 'MISS' }
        Write-Host ("  [{0}] {1,-9} {2}  ({3})" -f $flag, $s.Name, $s.Exe, $state)
    }
    Write-Host ("  日志目录：{0}" -f $LogRoot)
    if (-not (Test-Path $StaticRoot)) {
        Write-Host ("  [WARN] 前端产物不存在：{0}（Caddy 会 404，先 npm --prefix apps run build）" -f $StaticRoot) -ForegroundColor Yellow
    }
    if (-not $minioUser -or -not $minioPass) {
        Write-Host '  [WARN] .env 里 KB_S3_ACCESS_KEY/SECRET_KEY 为空，MinIO 服务将用默认 minioadmin 起（与应用不匹配）' -ForegroundColor Yellow
    } else {
        Write-Host ("  MinIO 凭据来源：{0}（用户 {1}）" -f $EnvFile, $minioUser)
    }
    Write-Host ''
}

function Test-Admin {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($identity)
    return $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Initialize-Dirs {
    foreach ($dir in @($DataRoot, $LogRoot)) {
        if (-not (Test-Path $dir)) {
            New-Item -ItemType Directory -Path $dir -Force | Out-Null
            Write-Ok "已创建目录 $dir"
        }
    }
}

function Stop-AllServices {
    # 必须按依赖**反序**停：kb-caddy 依赖 kb-api，Windows 会拒绝停被依赖的服务
    # （现象：kb-api: STOP: 停止控制被发送到其他正在运行的服务所依赖的服务）
    foreach ($name in @('kb-caddy', 'kb-api', 'kb-minio')) {
        $svc = Get-Service -Name $name -ErrorAction SilentlyContinue
        if (-not $svc -or $svc.Status -eq 'Stopped') { continue }
        & $NssmExe stop $name confirm 2>&1 | Out-Null
        if ($LASTEXITCODE -ne 0) {
            Write-Warn2 "$name 用 nssm 停止失败，改用 Stop-Service -Force"
            Stop-Service -Name $name -Force -ErrorAction SilentlyContinue
        }
        # 等待真正停下来（SCM 状态切换有延迟，否则后续 set 会被拒）
        for ($i = 0; $i -lt 20; $i++) {
            $svc.Refresh()
            if ($svc.Status -eq 'Stopped') { break }
            Start-Sleep -Milliseconds 300
        }
        $svc.Refresh()
        if ($svc.Status -ne 'Stopped') {
            Write-Warn2 "$name 仍为 $($svc.Status)，配置可能未完全生效"
        } else {
            Write-Ok "已停止 $name"
        }
    }
}

function Invoke-Nssm($s) {
    Write-Step "$($s.Name)（nssm）"
    if (-not (Test-Path $s.Exe)) { Write-Warn2 "跳过 $($s.Name)：缺 $($s.Exe)"; return }

    $svc = Get-Service -Name $s.Name -ErrorAction SilentlyContinue
    if ($svc -and $Force) {
        & $NssmExe remove $s.Name confirm | Out-Null
        Write-Ok "已移除旧服务 $($s.Name)（-Force）"
        $svc = $null
    }

    if ($svc) {
        # 幂等：已在册就只刷新程序与参数，避免 "CreateService(): 指定的服务已存在"
        # 停止动作由 Stop-AllServices 统一处理（含依赖顺序）
        & $NssmExe set $s.Name Application $s.Exe | Out-Null
        & $NssmExe set $s.Name AppParameters $s.Args | Out-Null
        Write-Ok "$($s.Name) 已存在，刷新程序与参数"
    } else {
        & $NssmExe install $s.Name $s.Exe $s.Args | Out-Null
        if ($LASTEXITCODE -ne 0) {
            Write-Err "nssm install $($s.Name) 失败（exit=$LASTEXITCODE），请检查 nssm.exe 与权限"
            return
        }
        Write-Ok "已创建服务 $($s.Name)"
    }

    & $NssmExe set $s.Name AppDirectory $s.Dir | Out-Null
    & $NssmExe set $s.Name DisplayName $s.Desc | Out-Null
    & $NssmExe set $s.Name Start SERVICE_AUTO_START | Out-Null
    & $NssmExe set $s.Name AppStdout (Join-Path $LogRoot "$($s.Name).out.log") | Out-Null
    & $NssmExe set $s.Name AppStderr (Join-Path $LogRoot "$($s.Name).err.log") | Out-Null
    & $NssmExe set $s.Name AppRotateFiles 1 | Out-Null
    & $NssmExe set $s.Name AppRotateOnline 1 | Out-Null
    & $NssmExe set $s.Name AppRotateBytes 10485760 | Out-Null
    & $NssmExe set $s.Name AppRestartDelay 5000 | Out-Null
    # AppExit 默认行为就是"非零退出即重启"，显式设置只会触发 nssm 的 "reset to default" 噪音，故不设
    if ($s.Deps.Count -gt 0) {
        & $NssmExe set $s.Name DependOnService @($s.Deps) | Out-Null
    }
    $pairs = @()
    foreach ($k in $s.Env.Keys) {
        if ($s.Env[$k]) { $pairs += "$k=$($s.Env[$k])" }
    }
    if ($pairs.Count -gt 0) {
        & $NssmExe set $s.Name AppEnvironmentExtra @pairs | Out-Null
        Write-Ok "$($s.Name) 环境变量：$($pairs -join ' , ')"
    } else {
        # 必须显式清空：nssm 的 AppEnvironmentExtra 是"粘住"的，不重置就会一直沿用旧值。
        # 踩过的坑：早期脚本给 kb-api 注入过 KB_APP_ENV=prod，环境变量优先级高于 .env，
        # 结果服务一直跑在 prod 档位 —— 占位接口不挂载，前端页面接口全 404，且难察觉。
        & $NssmExe reset $s.Name AppEnvironmentExtra | Out-Null
        Write-Ok "$($s.Name) 已清空附加环境变量（配置以 services\api\.env 为准）"
    }
}

function Invoke-NssmAll {
    Initialize-Dirs
    Stop-AllServices
    foreach ($s in $services) { Invoke-Nssm $s }

    Write-Step 'PostgreSQL 启动类型'
    $pg = Get-Service -Name 'postgresql-x64-16' -ErrorAction SilentlyContinue
    if ($pg) {
        if ($pg.StartType -ne 'Automatic') { Set-Service -Name $pg.Name -StartupType Automatic }
        $pg.Refresh()
        Write-Ok "$($pg.Name) = $($pg.StartType) / $($pg.Status)"
    } else {
        Write-Warn2 '未找到 postgresql-x64-16 服务，确认 PostgreSQL 是否已安装为服务'
    }
}

function Invoke-Scheduled {
    Initialize-Dirs
    Write-Warn2 '使用计划任务后端：开机触发、以 SYSTEM 运行（无服务恢复策略）'
    if (-not $minioUser -or -not $minioPass) {
        Write-Warn2 '计划的 MinIO 缺少凭据，先设置系统环境变量再注册'
    } else {
        [Environment]::SetEnvironmentVariable('MINIO_ROOT_USER', $minioUser, 'Machine')
        [Environment]::SetEnvironmentVariable('MINIO_ROOT_PASSWORD', $minioPass, 'Machine')
        Write-Ok '已写入系统环境变量 MINIO_ROOT_USER / MINIO_ROOT_PASSWORD（取自 .env）'
    }
    foreach ($s in $services) {
        if (-not (Test-Path $s.Exe)) { Write-Warn2 "跳过 $($s.Name)：缺 $($s.Exe)"; continue }
        $action = New-ScheduledTaskAction -Execute $s.Exe -Argument $s.Args -WorkingDirectory $s.Dir
        $trigger = New-ScheduledTaskTrigger -AtStartup
        $principal = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
        $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
            -StartWhenAvailable -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) `
            -MultipleInstances IgnoreNew
        Register-ScheduledTask -TaskName $s.Name -Action $action -Trigger $trigger -Principal $principal `
            -Settings $settings -Description $s.Desc -Force | Out-Null
        Write-Ok "已注册计划任务 $($s.Name)"
    }
    Write-Host ''
    Write-Warn2 '计划任务不继承 shell 环境变量：Caddy 的 KB_STATIC_ROOT 用默认值（脚本里写死 apps\dist）'
    Write-Host '  API 侧配置来自 services\api\.env，不需要系统环境变量。'
}

function Invoke-Uninstall {
    foreach ($s in $services) {
        if (Get-Service -Name $s.Name -ErrorAction SilentlyContinue) {
            if (Test-Path $NssmExe) { & $NssmExe stop $s.Name confirm | Out-Null; & $NssmExe remove $s.Name confirm | Out-Null }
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
    Write-Step '端口连通性（本机回环）'
    foreach ($port in @($ApiPort, $MinioPort, $CaddyPort)) {
        try {
            $tcp = New-Object Net.Sockets.TcpClient
            $ok = $tcp.ConnectAsync('127.0.0.1', $port).Wait(800)
            $tcp.Close()
            if ($ok) { Write-Ok "port $port LISTENING" } else { Write-Warn2 "port $port 未监听" }
        } catch {
            Write-Warn2 "port $port 未监听"
        }
    }
    Write-Step 'HTTP 健康检查'
    foreach ($url in @("http://127.0.0.1:$ApiPort/api/v1/healthz", "http://127.0.0.1:$CaddyPort/api/v1/healthz")) {
        try {
            $resp = Invoke-WebRequest $url -UseBasicParsing -TimeoutSec 5
            Write-Ok "$url → $($resp.StatusCode)"
        } catch {
            Write-Warn2 "$url 不可达"
        }
    }

    # 档位自检：服务进程实际跑在哪个 env（环境变量会覆盖 .env，历史上踩过 prod 残留的坑）
    $expectedEnv = Get-EnvValue $EnvFile 'KB_APP_ENV'
    if (-not $expectedEnv) { $expectedEnv = 'dev' }
    try {
        $health = Invoke-RestMethod "http://127.0.0.1:$ApiPort/api/v1/healthz" -TimeoutSec 5
        $actualEnv = $health.env
        if ($actualEnv -eq $expectedEnv) {
            Write-Ok "运行档位 env=$actualEnv（与 .env 一致）"
        } else {
            Write-Warn2 "运行档位 env=$actualEnv，但 .env 写的是 $expectedEnv —— 检查 nssm get kb-api AppEnvironmentExtra 是否有残留"
        }
    } catch {
        Write-Warn2 '无法读取 /healthz，跳过档位自检'
    }
    if (Test-Path $LogRoot) {
        Write-Step "错误日志尾部（$LogRoot）"
        Get-ChildItem $LogRoot -Filter '*.err.log' -ErrorAction SilentlyContinue |
            Where-Object { $_.Length -gt 0 } |
            ForEach-Object {
                Write-Host "  --- $($_.Name) ---" -ForegroundColor DarkGray
                Get-Content $_.FullName -Tail 6 | ForEach-Object { Write-Host "  $_" -ForegroundColor DarkGray }
            }
    }
}

function Invoke-StartAll {
    Write-Step '启动服务'
    foreach ($name in @('kb-minio', 'kb-api', 'kb-caddy')) {
        if (-not (Get-Service -Name $name -ErrorAction SilentlyContinue)) { continue }
        try {
            Start-Service -Name $name -ErrorAction Stop
            Write-Ok "已启动 $name"
        } catch {
            Write-Warn2 "启动 $name 失败：$($_.Exception.Message)"
        }
    }
    Start-Sleep -Seconds 3
    Invoke-Status
}

$effective = Resolve-Backend
if ($Action -eq 'dryrun') { Show-Plan $effective; exit 0 }
if ($Action -eq 'status') { Invoke-Status; exit 0 }
if ($Action -eq 'uninstall') {
    if (-not (Test-Admin)) { Write-Err '卸载服务需要管理员权限：请用“以管理员身份运行”的 PowerShell'; exit 3 }
    Invoke-Uninstall
    exit 0
}

Show-Plan $effective
if (-not (Test-Admin)) {
    Write-Err '注册服务需要管理员权限。请用“以管理员身份运行”的 PowerShell 重跑本脚本。'
    Write-Host '  先看一遍将要执行的命令：-Action dryrun' -ForegroundColor Yellow
    exit 3
}

if ($effective -eq 'nssm') { Invoke-NssmAll } else { Invoke-Scheduled }
if ($Start) { Invoke-StartAll }

Write-Host ''
if ($script:Problems.Count -gt 0) {
    Write-Host "完成，但有 $($script:Problems.Count) 条告警需要处理：" -ForegroundColor Yellow
    $script:Problems | ForEach-Object { Write-Host "  - $_" -ForegroundColor Yellow }
    Write-Host '带告警时不要急着验收，先按上面提示处理。' -ForegroundColor Yellow
} elseif ($Start) {
    Write-Ok '全部完成：已注册并拉起，健康检查与档位自检通过'
    Write-Host '验证"重启自愈"：重启整机 → 登录前别手动启动任何程序 → 再跑 -Action status。' -ForegroundColor Yellow
} else {
    Write-Ok '全部完成（服务已注册，尚未启动）'
    Write-Host '启动：Start-Service kb-minio, kb-api, kb-caddy' -ForegroundColor Yellow
    Write-Host '或直接一步到位：-Action install -Start' -ForegroundColor Yellow
}
