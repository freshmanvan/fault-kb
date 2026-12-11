<#
.SYNOPSIS
    设置/重置数据库口令，并把正确的 KB_DATABASE_URL 写进 services\api\.env。

.DESCRIPTION
    解决最常见的两类问题：
      1) `password authentication failed for user "kb"` —— .env 里还是占位密码；
      2) 忘了 kb 角色密码 —— 用 -ResetRole 以超级用户身份重设。

    默认只写 .env（不碰数据库）；加 -ResetRole 才改数据库里的密码，
    两者建议一起用，保证"库里的密码"和".env 里的密码"一致。

    本文件必须保存为 UTF-8 with BOM。

.PARAMETER Password
    要给 kb 角色设置的新密码；同时写入 .env。

.PARAMETER ResetRole
    以超级用户身份执行 ALTER ROLE（会提示输入 postgres 密码）。

.EXAMPLE
    # 只把已知密码写进 .env
    powershell -ExecutionPolicy Bypass -File scripts\set-db-password.ps1 -Password "KbDev_2026_ChangeMe"

.EXAMPLE
    # 重设数据库密码并同步写入 .env（推荐，忘记旧密码时用）
    powershell -ExecutionPolicy Bypass -File scripts\set-db-password.ps1 -Password "KbDev_2026_ChangeMe" -ResetRole
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$Password,

    [string]$User = "kb",
    [string]$Database = "kb",
    [string]$HostName = "127.0.0.1",
    [int]$Port = 5432,

    [switch]$ResetRole,
    [string]$SuperUser = "postgres",
    [string]$SuperPasswordPlain,
    [string]$PgBin,
    [string]$EnvFile
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
if (-not $EnvFile) { $EnvFile = Join-Path $RepoRoot "services\api\.env" }
$ExampleFile = Join-Path $RepoRoot "services\api\.env.example"

if ([string]::IsNullOrWhiteSpace($Password)) {
    Write-Host "[FAIL] 密码不能为空" -ForegroundColor Red
    exit 1
}
if ($Password.Length -lt 8) {
    Write-Host "[WARN] 密码少于 8 位，建议至少 16 位" -ForegroundColor Yellow
}

function Resolve-PgBin {
    param([string]$Hint)
    if ($Hint -and (Test-Path (Join-Path $Hint "psql.exe"))) { return $Hint }
    $candidates = New-Object System.Collections.ArrayList
    foreach ($svcName in @("postgresql-x64-16", "postgresql-x64-17", "postgresql-x64-18")) {
        $key = "HKLM:\SYSTEM\CurrentControlSet\Services\$svcName"
        try {
            $ip = (Get-ItemProperty -Path $key -ErrorAction Stop).ImagePath
            $m = [regex]::Match($ip, '"?([A-Za-z]:\\[^"]+?)\\bin\\')
            if ($m.Success) { [void]$candidates.Add($m.Groups[1].Value + "\bin") }
        }
        catch { }
    }
    foreach ($p in @("D:\PostgreSQL\16\bin", "D:\PostgreSQL\17\bin",
                     "C:\Program Files\PostgreSQL\16\bin", "C:\Program Files\PostgreSQL\17\bin")) {
        [void]$candidates.Add($p)
    }
    $cmd = Get-Command psql -ErrorAction SilentlyContinue
    if ($cmd) { [void]$candidates.Add((Split-Path $cmd.Source)) }
    foreach ($c in $candidates) {
        if ($c -and (Test-Path (Join-Path $c "psql.exe"))) { return $c }
    }
    return $null
}

# ------------------------------------------------------------------ 1) 可选：改库里的密码
if ($ResetRole) {
    $bin = Resolve-PgBin -Hint $PgBin
    if (-not $bin) {
        Write-Host "[FAIL] 未找到 psql.exe，请用 -PgBin 指定" -ForegroundColor Red
        exit 1
    }
    $psql = Join-Path $bin "psql.exe"

    if (-not $SuperPasswordPlain) {
        $sec = Read-Host -AsSecureString "请输入 $SuperUser 超级用户密码"
        $bstr = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec)
        $SuperPasswordPlain = [System.Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr)
        [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
    }

    # SQL 里单引号需转义为两个单引号
    $escaped = $Password.Replace("'", "''")
    $sql = "ALTER ROLE `"$User`" WITH LOGIN PASSWORD '$escaped';"

    $oldPg = $env:PGPASSWORD
    $oldEnc = $env:PGCLIENTENCODING
    try {
        $env:PGPASSWORD = $SuperPasswordPlain
        $env:PGCLIENTENCODING = "UTF8"
        Write-Host ("-> ALTER ROLE {0} ..." -f $User) -NoNewline
        & $psql -U $SuperUser -h $HostName -p $Port -d postgres -v ON_ERROR_STOP=1 -c $sql 2>&1 | Out-Null
        if ($LASTEXITCODE -ne 0) {
            Write-Host "  [FAIL]" -ForegroundColor Red
            Write-Host "   密码错误或权限不足；可改用 psql 手工执行：" -ForegroundColor DarkGray
            Write-Host ("   ALTER ROLE {0} WITH LOGIN PASSWORD '<新密码>';" -f $User) -ForegroundColor DarkGray
            exit 1
        }
        Write-Host "  [OK]" -ForegroundColor Green
    }
    finally {
        if ($null -eq $oldPg) { Remove-Item Env:\PGPASSWORD -ErrorAction SilentlyContinue }
        else { $env:PGPASSWORD = $oldPg }
        if ($null -eq $oldEnc) { Remove-Item Env:\PGCLIENTENCODING -ErrorAction SilentlyContinue }
        else { $env:PGCLIENTENCODING = $oldEnc }
    }
}

# ------------------------------------------------------------------ 2) 写 .env
$dsn = "postgresql+psycopg://{0}:{1}@{2}:{3}/{4}" -f $User, $Password, $HostName, $Port, $Database

if (-not (Test-Path $EnvFile)) {
    if (Test-Path $ExampleFile) {
        Copy-Item $ExampleFile $EnvFile
        Write-Host "已从 .env.example 创建 .env" -ForegroundColor DarkGray
    }
    else {
        New-Item -ItemType File -Path $EnvFile -Force | Out-Null
    }
}

$lines = Get-Content $EnvFile -Encoding UTF8
$found = $false
for ($i = 0; $i -lt $lines.Count; $i++) {
    if ($lines[$i] -match '^\s*KB_DATABASE_URL\s*=') {
        $lines[$i] = "KB_DATABASE_URL=$dsn"
        $found = $true
        break
    }
}
if (-not $found) {
    $lines += "KB_DATABASE_URL=$dsn"
}
# 统一写 UTF-8（无 BOM，dotenv 解析更稳）
$content = ($lines -join "`n") + "`n"
[System.IO.File]::WriteAllText($EnvFile, $content, (New-Object System.Text.UTF8Encoding($false)))

# ------------------------------------------------------------------ 3) 验证并输出
$masked = $dsn -replace ":[^:@]+@", ":***@"
Write-Host ""
Write-Host ("[OK] 已写入 {0}" -f $EnvFile) -ForegroundColor Green
Write-Host ("     KB_DATABASE_URL=" + $masked) -ForegroundColor Yellow
Write-Host ""

$py = Join-Path $RepoRoot ".venv\Scripts\python.exe"
if (Test-Path $py) {
    Write-Host "-> 用 psycopg 实测连接" -NoNewline
    Push-Location (Join-Path $RepoRoot "services\api")
    try {
        # 注意：代码里只用单引号，避免 PowerShell 向原生进程传参时剥掉双引号
        $probe = @'
import psycopg
from app.core.config import settings
url = settings.database_url.replace('postgresql+psycopg://', 'postgresql://')
try:
    with psycopg.connect(url, connect_timeout=5) as conn:
        with conn.cursor() as cur:
            cur.execute('select current_database(), current_user, count(*) from information_schema.tables where table_schema=%s', ('public',))
            db, usr, cnt = cur.fetchone()
            print('  [OK] db=%s user=%s public_tables=%s' % (db, usr, cnt))
except Exception as exc:
    print('  [FAIL] %s' % exc)
    raise SystemExit(1)
'@
        & $py -c $probe
        $code = $LASTEXITCODE
    }
    finally {
        Pop-Location
    }
    if ($code -ne 0) {
        Write-Host ""
        Write-Host "连接仍然失败，请检查：" -ForegroundColor Yellow
        Write-Host "  1) PostgreSQL 服务是否在跑：Get-Service postgresql*" -ForegroundColor DarkGray
        Write-Host "  2) 是否加 -ResetRole 同步改了库里的密码" -ForegroundColor DarkGray
        Write-Host "  3) pg_hba.conf 认证方式是否为 scram-sha-256" -ForegroundColor DarkGray
        exit 1
    }
}

Write-Host ""
Write-Host "下一步：" -ForegroundColor Cyan
Write-Host "  cd services\api" -ForegroundColor DarkGray
Write-Host "  ..\..\.venv\Scripts\python.exe -m alembic upgrade head" -ForegroundColor DarkGray
