<#
.SYNOPSIS
    以 UTF-8 环境运行 psql，彻底避免 Windows 控制台中文乱码。

.DESCRIPTION
    psql 在 Windows 上有两个编码来源，任一不匹配终端就会乱码：
      1) 客户端编码 client_encoding —— 决定查询结果/服务器消息的字节编码
      2) 本地化消息（gettext）—— 决定 "错误:" "注意:" 这类**前缀**的编码

    本脚本一次性对齐三件事：
      · chcp 65001  + [Console]::OutputEncoding = UTF8   → 终端按 UTF-8 解
      · PGCLIENTENCODING = UTF8                          → psql 按 UTF-8 发
      · LC_MESSAGES / LANG = C                           → psql 只用英文消息前缀
      并且执行完自动还原，不污染当前会话。

    本文件必须保存为 UTF-8 with BOM。

.PARAMETER Database
    目标库，默认 kb。

.PARAMETER User
    用户名，默认 postgres。

.PARAMETER File
    要执行的 .sql 文件（相对仓库根或绝对路径）。

.PARAMETER Command
    内联 SQL（与 -File 二选一），例：-Command "select version();"

.PARAMETER PgBin
    PostgreSQL 的 bin 目录；不传则自动探测。

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File scripts\pg.ps1 -File db\init\099_verify.sql
    powershell -File scripts\pg.ps1 -Database kb -Command "select extname from pg_extension;"
#>
[CmdletBinding()]
param(
    [string]$Database = "kb",
    [string]$User = "postgres",
    [string]$HostName = "127.0.0.1",
    [int]$Port = 5432,
    [string]$File,
    [string]$Command,
    [string]$PgBin
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot

if (-not $File -and -not $Command) {
    Write-Host ""
    Write-Host "usage:" -ForegroundColor Yellow
    Write-Host "  powershell -ExecutionPolicy Bypass -File scripts\pg.ps1 -File db\init\099_verify.sql"
    Write-Host "  powershell -File scripts\pg.ps1 -Database postgres -File db\init\003_tuning.sql"
    Write-Host "  powershell -File scripts\pg.ps1 -Command `"select extname from pg_extension;`""
    Write-Host ""
    Write-Host "optional: -User <name>  -Port <port>  -HostName <host>  -PgBin <psql dir>" -ForegroundColor DarkGray
    exit 2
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

$bin = Resolve-PgBin -Hint $PgBin
if (-not $bin) {
    Write-Host "[FAIL] 未找到 psql.exe，请用 -PgBin 指定（本机为 D:\PostgreSQL\16\bin）" -ForegroundColor Red
    exit 1
}
$psql = Join-Path $bin "psql.exe"

# ---- 保存现场 ----
$oldClient = $env:PGCLIENTENCODING
$oldLang = $env:LC_MESSAGES
$oldLANG = $env:LANG
$oldConsole = $null
$oldCodePage = $null

try {
    # ---- 对齐编码 ----
    try { $oldConsole = [Console]::OutputEncoding } catch { }
    try { $oldCodePage = [Console]::OutputEncoding.CodePage } catch { }
    try {
        [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
        & chcp.com 65001 | Out-Null
    }
    catch { }

    $env:PGCLIENTENCODING = "UTF8"
    $env:LC_MESSAGES = "C"
    $env:LANG = "C"

    # 服务器端消息本地化由服务器 lc_messages 决定；超级用户可在会话级覆盖为英文，
    # 这样错误/提示都是 ASCII，任何代码页下都不会乱码。
    $oldOptions = $env:PGOPTIONS
    if ($User -eq "postgres") {
        $env:PGOPTIONS = "-c lc_messages=C"
    }

    # ---- 组装并执行 ----
    $arguments = @("-U", $User, "-h", $HostName, "-p", "$Port", "-d", $Database, "-v", "ON_ERROR_STOP=1")
    if ($File) {
        $path = $File
        if (-not [System.IO.Path]::IsPathRooted($path)) { $path = Join-Path $RepoRoot $path }
        if (-not (Test-Path $path)) {
            Write-Host "[FAIL] 找不到 SQL 文件：$path" -ForegroundColor Red
            exit 1
        }
        $arguments += @("-f", $path)
    }
    else {
        $arguments += @("-c", $Command)
    }

    Write-Host "psql: $psql" -ForegroundColor DarkGray
    & $psql @arguments
    $code = $LASTEXITCODE
}
finally {
    if ($null -eq $oldOptions) { Remove-Item Env:\PGOPTIONS -ErrorAction SilentlyContinue }
    else { $env:PGOPTIONS = $oldOptions }

    if ($null -eq $oldClient) { Remove-Item Env:\PGCLIENTENCODING -ErrorAction SilentlyContinue }
    else { $env:PGCLIENTENCODING = $oldClient }

    if ($null -eq $oldLang) { Remove-Item Env:\LC_MESSAGES -ErrorAction SilentlyContinue }
    else { $env:LC_MESSAGES = $oldLang }

    if ($null -eq $oldLANG) { Remove-Item Env:\LANG -ErrorAction SilentlyContinue }
    else { $env:LANG = $oldLANG }

    if ($oldConsole) { try { [Console]::OutputEncoding = $oldConsole } catch { } }
    if ($oldCodePage) { try { & chcp.com $oldCodePage | Out-Null } catch { } }
}

exit $code
