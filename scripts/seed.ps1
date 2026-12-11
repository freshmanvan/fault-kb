<#
.SYNOPSIS
    执行种子数据（I1-2）：演示账号 / 配置阈值 / 预警规则 / 字典。

.DESCRIPTION
    幂等：重复执行不会产生重复数据，也不会覆盖已存在的账号密码（除非 -ResetPassword）。
    本文件必须保存为 UTF-8 with BOM。

.PARAMETER Password
    演示账号密码；不传则用 .env 的 KB_SEED_PASSWORD（默认 Kb@123456）。

.PARAMETER ResetPassword
    把已存在演示账号的密码重设为指定值。

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File scripts\seed.ps1
    powershell -File scripts\seed.ps1 -Password "Kb@2026Demo" -ResetPassword
#>
[CmdletBinding()]
param(
    [string]$Password,
    [switch]$ResetPassword
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$ApiDir = Join-Path $RepoRoot "services\api"
$py = Join-Path $RepoRoot ".venv\Scripts\python.exe"

if (-not (Test-Path $py)) {
    Write-Host "[FAIL] 未找到 .venv，请先按 README 建虚拟环境" -ForegroundColor Red
    exit 1
}

Push-Location $ApiDir
try {
    $arguments = @("-m", "app.db.seed")
    if ($Password) { $arguments += @("--password", $Password) }
    if ($ResetPassword) { $arguments += "--reset-password" }

    & $py @arguments
    if ($LASTEXITCODE -ne 0) {
        Write-Host ""
        Write-Host "[FAIL] seed 执行失败：先确认 .env 里的 KB_DATABASE_URL 可用" -ForegroundColor Red
        Write-Host "       可用 scripts\set-db-password.ps1 修正连接串" -ForegroundColor DarkGray
        exit 1
    }
}
finally {
    Pop-Location
}
