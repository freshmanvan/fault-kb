<#
.SYNOPSIS
    生成 deployment.lock —— 部署固化清单。

.DESCRIPTION
    本系统"装完即冻结、不做版本升级"，因此环境的可核对快照就是交付身份：
    tag + deployment.lock 一起归档，将来重建/交付/验收都按它逐项比对
    （设计 14.4 / 附录 I.3）。

    生成后请提交到仓库（每次正式部署前重新生成）。

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File scripts\gen-deployment-lock.ps1
    powershell -File scripts\gen-deployment-lock.ps1 -OutFile D:\交付\deployment.lock
#>
[CmdletBinding()]
param(
    [string]$OutFile = ""
)

$ErrorActionPreference = "Continue"
$RepoRoot = Split-Path -Parent $PSScriptRoot
if ([string]::IsNullOrEmpty($OutFile)) {
    $OutFile = Join-Path $RepoRoot "deployment.lock"
}

$lines = New-Object System.Collections.ArrayList
function Add-Line([string]$text) { [void]$lines.Add($text) }

$now = Get-Date
Add-Line "# deployment.lock —— 部署固化清单（自动生成，请随交付归档）"
Add-Line ("# 生成时间: " + $now.ToString("yyyy-MM-ddTHH:mm:ssK"))
Add-Line "# 说明: 本文件记录部署环境的确切版本组合。系统装完即冻结，重建时按此逐项复原。"
Add-Line ""

# ---- 操作系统 ----
$os = $null
try { $os = Get-CimInstance -ClassName Win32_OperatingSystem -ErrorAction Stop } catch { $os = $null }
Add-Line "[os]"
if ($os) {
    Add-Line ("caption   = " + $os.Caption)
    Add-Line ("version   = " + $os.Version + " (build " + $os.BuildNumber + ")")
}
else {
    # CIM 被策略/权限挡住时的兜底
    Add-Line ("caption   = " + $env:OS)
    Add-Line ("version   = " + [System.Environment]::OSVersion.VersionString)
}
Add-Line ("hostname  = " + $env:COMPUTERNAME)
Add-Line ("timezone  = " + (Get-TimeZone).Id)
Add-Line ""

# ---- 运行时 ----
Add-Line "[runtime]"
$rootVenvPy = Join-Path $RepoRoot ".venv\Scripts\python.exe"
$apiVenvPy = Join-Path $RepoRoot "services\api\.venv\Scripts\python.exe"
if (Test-Path $rootVenvPy) {
    $pyExe = $rootVenvPy
    Add-Line "source    = .venv（仓库根虚拟环境）"
}
elseif (Test-Path $apiVenvPy) {
    $pyExe = $apiVenvPy
    Add-Line "source    = services/api/.venv（项目虚拟环境）"
}
else {
    $pyExe = "python"
    Add-Line "source    = 系统解释器（未检测到项目 .venv —— 交付前请用项目 venv 重新生成本文件）"
}
try {
    $pyVer = (& $pyExe --version 2>&1) -join " "
    Add-Line ("python    = " + $pyVer)
}
catch {
    Add-Line "python    = <unknown>"
}
try {
    $nodeVer = (& node --version 2>&1) -join " "
    Add-Line ("node      = " + $nodeVer)
}
catch {
    Add-Line "node      = <not installed>"
}
try {
    $npmVer = (& npm --version 2>&1) -join " "
    Add-Line ("npm       = " + $npmVer)
}
catch {
    Add-Line "npm       = <not installed>"
}
# 前端依赖版本（以 apps/package-lock.json 为准，这里只记关键包）
$webPkg = Join-Path $RepoRoot "apps\package.json"
if (Test-Path $webPkg) {
    try {
        $pkg = Get-Content $webPkg -Raw -Encoding UTF8 | ConvertFrom-Json
        $deps = $pkg.dependencies
        Add-Line ("vue       = " + $deps.vue)
        Add-Line ("element+  = " + $deps.'element-plus')
        Add-Line ("vite      = " + $pkg.devDependencies.vite)
        Add-Line ("typescript= " + $pkg.devDependencies.typescript)
    }
    catch {
        Add-Line "web       = <apps/package.json 解析失败>"
    }
}
Add-Line ""

# ---- Python 依赖（精确版本） ----
Add-Line "[python-packages]"
try {
    $freeze = & $pyExe -m pip freeze --disable-pip-version-check 2>$null
    $sorted = $freeze | Sort-Object -CaseSensitive
    foreach ($p in $sorted) {
        if (-not [string]::IsNullOrWhiteSpace($p)) { Add-Line ("  " + $p) }
    }
}
catch {
    Add-Line "  <pip freeze failed>"
}
Add-Line ""

# ---- GPU / 驱动 ----
Add-Line "[gpu]"
$smi = Get-Command nvidia-smi -ErrorAction SilentlyContinue
if ($smi) {
    try {
        $drv = (& nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv,noheader 2>&1)
        foreach ($row in $drv) {
            if (-not [string]::IsNullOrWhiteSpace($row)) { Add-Line ("  " + $row) }
        }
        $cuda = (& nvidia-smi --query-gpu=driver_version --format=csv,noheader 2>&1 | Select-Object -First 1)
        Add-Line ("  driver    = " + $cuda)
    }
    catch {
        Add-Line "  <nvidia-smi failed>"
    }
}
else {
    Add-Line "  <nvidia-smi not found>"
}
Add-Line ""

# ---- 代码版本 ----
Add-Line "[git]"
$git = Get-Command git -ErrorAction SilentlyContinue
if ($git) {
    Push-Location $RepoRoot
    try {
        $commit = (& git rev-parse --short HEAD 2>&1) -join ""
        $branch = (& git rev-parse --abbrev-ref HEAD 2>&1) -join ""
        $tag = (& git describe --tags --always 2>&1) -join ""
        Add-Line ("  commit = " + $commit)
        Add-Line ("  branch = " + $branch)
        Add-Line ("  tag    = " + $tag)
        $dirty = (& git status --porcelain 2>&1)
        if ($dirty) { Add-Line "  dirty  = YES（有未提交改动，交付前请清理）" }
        else { Add-Line "  dirty  = no" }
    }
    finally {
        Pop-Location
    }
}
else {
    Add-Line "  <git not installed>"
}
Add-Line ""

[System.IO.File]::WriteAllLines($OutFile, $lines, (New-Object System.Text.UTF8Encoding($true)))
Write-Host "已生成: $OutFile" -ForegroundColor Green
Write-Host "行数: $($lines.Count)" -ForegroundColor DarkGray
