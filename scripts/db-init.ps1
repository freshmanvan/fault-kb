<#
.SYNOPSIS
    数据库初始化（I0-1）：建角色 / 建库 / 装扩展 / 可选调优 / 验收自检。

.DESCRIPTION
    按顺序执行 db\init\ 下的 SQL：
      001_role_and_db.sql  建角色 kb 与库 kb（幂等）
      002_extensions.sql   装 vector / pg_trgm / ltree（需超级用户）
      003_tuning.sql       参数调优（-Tuning 时才执行，改完需要重启服务）
      099_verify.sql       验收自检

    本文件必须保存为 UTF-8 with BOM。

.PARAMETER SuperPassword
    postgres 超级用户密码。不传则交互式安全输入（不回显）。

.PARAMETER AppPassword
    应用角色 kb 的密码。不传则自动生成 24 位强密码并打印一次。

.PARAMETER HostName
    数据库主机，默认 127.0.0.1。

.PARAMETER Port
    端口，默认 5432。

.PARAMETER Tuning
    同时执行参数调优。

.PARAMETER PgBin
    PostgreSQL 的 bin 目录；不传则自动探测。

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File scripts\db-init.ps1
    powershell -ExecutionPolicy Bypass -File scripts\db-init.ps1 -Tuning
#>
[CmdletBinding()]
param(
    [string]$SuperUser = "postgres",
    [string]$AppUser = "kb",
    [string]$AppDb = "kb",
    [System.Security.SecureString]$SuperPassword,
    [string]$SuperPasswordPlain,
    [string]$AppPassword,
    [string]$HostName = "127.0.0.1",
    [int]$Port = 5432,
    [switch]$Tuning,
    [string]$PgBin
)

# 密码：优先用 SecureString 或交互输入；-SuperPasswordPlain 仅供自动化/自测
if ($SuperPasswordPlain) {
    $SuperPassword = ConvertTo-SecureString $SuperPasswordPlain -AsPlainText -Force
}

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$InitDir = Join-Path $RepoRoot "db\init"

function Write-Step {
    param([string]$Text)
    Write-Host ""
    Write-Host ("=" * 66) -ForegroundColor DarkGray
    Write-Host "  $Text" -ForegroundColor Cyan
    Write-Host ("=" * 66) -ForegroundColor DarkGray
}

function Resolve-PgBin {
    param([string]$Hint)

    if ($Hint) {
        if (Test-Path (Join-Path $Hint "psql.exe")) { return $Hint }
    }

    $candidates = New-Object System.Collections.ArrayList

    $svcNames = @("postgresql-x64-16", "postgresql-x64-17", "postgresql-x64-18")
    foreach ($svcName in $svcNames) {
        $key = "HKLM:\SYSTEM\CurrentControlSet\Services\$svcName"
        try {
            $ip = (Get-ItemProperty -Path $key -ErrorAction Stop).ImagePath
            $m = [regex]::Match($ip, '"?([A-Za-z]:\\[^"]+?)\\bin\\')
            if ($m.Success) { [void]$candidates.Add($m.Groups[1].Value + "\bin") }
        }
        catch {
            # 读不到注册表就跳过，继续用下面的常见路径
        }
    }

    $common = @(
        "D:\PostgreSQL\16\bin",
        "D:\PostgreSQL\17\bin",
        "C:\Program Files\PostgreSQL\16\bin",
        "C:\Program Files\PostgreSQL\17\bin",
        "C:\Program Files\PostgreSQL\18\bin"
    )
    foreach ($p in $common) { [void]$candidates.Add($p) }

    $cmd = Get-Command psql -ErrorAction SilentlyContinue
    if ($cmd) { [void]$candidates.Add((Split-Path $cmd.Source)) }

    foreach ($c in $candidates) {
        if ($c -and (Test-Path (Join-Path $c "psql.exe"))) { return $c }
    }
    return $null
}

function New-StrongPassword {
    param([int]$Length = 24)

    $charset = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789_-"
    $rng = New-Object System.Security.Cryptography.RNGCryptoServiceProvider
    $bytes = New-Object byte[] $Length
    $rng.GetBytes($bytes)
    $sb = New-Object System.Text.StringBuilder
    foreach ($b in $bytes) {
        [void]$sb.Append($charset[$b % $charset.Length])
    }
    return $sb.ToString()
}

function Invoke-Psql {
    param(
        [string]$PsqlPath,
        [string]$User,
        [string]$Database,
        [string[]]$ExtraArgs
    )

    $arguments = @(
        "-U", $User,
        "-h", $HostName,
        "-p", "$Port",
        "-d", $Database,
        "-v", "ON_ERROR_STOP=1"
    )
    $arguments += $ExtraArgs

    & $PsqlPath @arguments
    return $LASTEXITCODE
}

# ---------------------------------------------------------------- 前置检查
$bin = Resolve-PgBin -Hint $PgBin
if (-not $bin) {
    Write-Host "[FAIL] 未找到 psql.exe：请用 -PgBin 指定，例如 -PgBin 'D:\PostgreSQL\16\bin'" -ForegroundColor Red
    exit 1
}
$psql = Join-Path $bin "psql.exe"
Write-Host "psql: $psql" -ForegroundColor DarkGray
& $psql --version

$required = @("001_role_and_db.sql", "002_extensions.sql", "099_verify.sql")
foreach ($f in $required) {
    if (-not (Test-Path (Join-Path $InitDir $f))) {
        Write-Host "[FAIL] 缺少 SQL 文件：db\init\$f" -ForegroundColor Red
        exit 1
    }
}

# ---------------------------------------------------------------- 密码
if (-not $SuperPassword) {
    $SuperPassword = Read-Host -AsSecureString "请输入 $SuperUser 超级用户密码"
}
$bstr = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($SuperPassword)
$superPlain = [System.Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr)

$generated = $false
if ([string]::IsNullOrEmpty($AppPassword)) {
    $AppPassword = New-StrongPassword -Length 24
    $generated = $true
}

$oldPgPassword = $env:PGPASSWORD
$oldClientEncoding = $env:PGCLIENTENCODING
$oldConsoleEncoding = $null
$failed = $false
try {
    # 让 psql 输出 UTF-8 并与控制台对齐，避免中文乱码
    # （psql 在 Windows 上会按 client_encoding 切换控制台代码页，默认跟随系统 GBK）
    $env:PGCLIENTENCODING = 'UTF8'
    try {
        $oldConsoleEncoding = [Console]::OutputEncoding
        [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
    }
    catch {
        # 某些宿主控制台不允许改，忽略即可，不影响 SQL 执行
    }

    # ------------------------------------------------------------ 001
    Write-Step "001 建角色 $AppUser 与库 $AppDb"
    $env:PGPASSWORD = $superPlain
    $code = Invoke-Psql -PsqlPath $psql -User $SuperUser -Database "postgres" -ExtraArgs @(
        "-v", "kb_password=$AppPassword",
        "-f", (Join-Path $InitDir "001_role_and_db.sql")
    )
    if ($code -ne 0) { throw "001 执行失败（exit=$code）" }

    # ------------------------------------------------------------ 002
    Write-Step "002 安装扩展（vector / pg_trgm / ltree）"
    $code = Invoke-Psql -PsqlPath $psql -User $SuperUser -Database $AppDb -ExtraArgs @(
        "-f", (Join-Path $InitDir "002_extensions.sql")
    )
    if ($code -ne 0) { throw "002 执行失败（exit=$code）" }

    # ------------------------------------------------------------ 003（可选）
    if ($Tuning) {
        Write-Step "003 参数调优"
        $code = Invoke-Psql -PsqlPath $psql -User $SuperUser -Database "postgres" -ExtraArgs @(
            "-f", (Join-Path $InitDir "003_tuning.sql")
        )
        if ($code -ne 0) { throw "003 执行失败（exit=$code）" }
    }

    # ------------------------------------------------------------ 099
    Write-Step "099 验收自检"
    $code = Invoke-Psql -PsqlPath $psql -User $SuperUser -Database $AppDb -ExtraArgs @(
        "-f", (Join-Path $InitDir "099_verify.sql")
    )
    if ($code -ne 0) { throw "099 自检失败（exit=$code）" }

    # ------------------------------------------------------------ 完成
    Write-Step "完成"
    Write-Host "数据库已就绪。请把下面这行写入 services\api\.env（.env 不入库）：" -ForegroundColor Green
    Write-Host ""
    $dsn = "postgresql+psycopg://{0}:{1}@{2}:{3}/{4}" -f $AppUser, $AppPassword, $HostName, $Port, $AppDb
    Write-Host ("KB_DATABASE_URL=" + $dsn) -ForegroundColor Yellow
    Write-Host ""
    if ($generated) {
        Write-Host "警告：该密码是本次随机生成的，只显示这一次，请立刻保存到密码库。" -ForegroundColor Yellow
    }
    if ($Tuning) {
        Write-Host "警告：已修改 shared_buffers 等参数，需重启 PostgreSQL 服务才完全生效：" -ForegroundColor Yellow
        Write-Host "      Restart-Service postgresql-x64-16   （需管理员）" -ForegroundColor Yellow
    }
}
catch {
    $failed = $true
    Write-Host ""
    Write-Host ("[FAIL] " + $_.Exception.Message) -ForegroundColor Red
    Write-Host "        常见原因：超级用户密码错误 / 服务未启动 / pg_hba.conf 认证方式不符" -ForegroundColor DarkGray
}
finally {
    if ($null -eq $oldClientEncoding) {
        Remove-Item Env:\PGCLIENTENCODING -ErrorAction SilentlyContinue
    }
    else {
        $env:PGCLIENTENCODING = $oldClientEncoding
    }
    if ($oldConsoleEncoding) {
        try { [Console]::OutputEncoding = $oldConsoleEncoding } catch { }
    }
    if ($null -eq $oldPgPassword) {
        Remove-Item Env:\PGPASSWORD -ErrorAction SilentlyContinue
    }
    else {
        $env:PGPASSWORD = $oldPgPassword
    }
    if ($bstr) { [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }
    $superPlain = $null
}

if ($failed) { exit 1 }
exit 0
