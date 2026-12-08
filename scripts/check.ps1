<#
.SYNOPSIS
    本地一键门禁：后端 lint + 格式检查 + 单测；前端就绪后自动联动。

.DESCRIPTION
    与 GitHub Actions 保持同一套检查项，保证"本地绿 = CI 绿"。
    PowerShell 5.1 兼容（不使用 ?? / 三元 / pwsh 专有语法）。

.PARAMETER SkipApi
    跳过后端检查（只跑前端）。

.PARAMETER SkipWeb
    跳过前端检查（只跑后端）。

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File scripts\check.ps1
#>
[CmdletBinding()]
param(
    [switch]$SkipApi,
    [switch]$SkipWeb
)

$ErrorActionPreference = "Continue"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$ApiDir = Join-Path $RepoRoot "services\api"
$failures = New-Object System.Collections.ArrayList

function Write-Section([string]$title) {
    Write-Host ""
    Write-Host ("=" * 68) -ForegroundColor DarkGray
    Write-Host "  $title" -ForegroundColor Cyan
    Write-Host ("=" * 68) -ForegroundColor DarkGray
}

function Invoke-Step([string]$name, [string]$workDir, [scriptblock]$action) {
    Write-Host "-> $name" -NoNewline
    Push-Location $workDir
    try {
        & $action
        $code = $LASTEXITCODE
    }
    finally {
        Pop-Location
    }
    if ($code -eq 0) {
        Write-Host "  [PASS]" -ForegroundColor Green
    }
    else {
        Write-Host "  [FAIL] exit=$code" -ForegroundColor Red
        [void]$failures.Add($name)
    }
}

function Resolve-Python {
    # 约定：仓库根 .venv（monorepo 共用一个虚拟环境）；兼容放在 services\api\.venv 的情况
    $rootVenv = Join-Path $RepoRoot ".venv\Scripts\python.exe"
    if (Test-Path $rootVenv) { return $rootVenv }
    $apiVenv = Join-Path $ApiDir ".venv\Scripts\python.exe"
    if (Test-Path $apiVenv) { return $apiVenv }
    Write-Host "[warn] 未找到 .venv（仓库根或 services\api），回退到系统 python（可能缺少依赖）" -ForegroundColor Yellow
    return "python"
}

# ---------------------------------------------------------------- 后端
if (-not $SkipApi) {
    Write-Section "API · lint + format + test"

    $py = Resolve-Python
    Write-Host "python: $py"

    # pip 可用性：venv 建坏时（ensurepip 失败）python.exe 在但 pip 不在
    & $py -m pip --version 2>$null | Out-Null
    if ($LASTEXITCODE -ne 0) {
        Write-Host ""
        Write-Host "[FAIL] 该解释器没有可用的 pip（venv 可能建坏了）。修复（在仓库根）：" -ForegroundColor Red
        Write-Host "       rmdir /s /q .venv" -ForegroundColor Yellow
        Write-Host "       python -m pip install virtualenv" -ForegroundColor Yellow
        Write-Host "       python -m virtualenv .venv --python 3.12" -ForegroundColor Yellow
        Write-Host ""
        exit 2
    }

    # 依赖预检：缺依赖时给出可执行的修复命令，而不是抛一堆 ImportError
    & $py -c "import fastapi, pytest" 2>$null
    if ($LASTEXITCODE -ne 0) {
        Write-Host ""
        Write-Host "[FAIL] 后端依赖未安装。请先执行：" -ForegroundColor Red
        Write-Host "       cd services\api" -ForegroundColor Yellow
        Write-Host "       $py -m pip install -e `".[dev]`"" -ForegroundColor Yellow
        Write-Host "       （若无网络，见 README 第 3 节的镜像/离线安装说明）" -ForegroundColor DarkGray
        Write-Host ""
        exit 2
    }

    Invoke-Step "ruff check"        $ApiDir { & $py -m ruff check app tests }
    Invoke-Step "ruff format check" $ApiDir { & $py -m ruff format --check app tests }
    Invoke-Step "pytest"           $ApiDir { & $py -m pytest -q }
}

# ---------------------------------------------------------------- 前端
if (-not $SkipWeb) {
    Write-Section "WEB · lint + typecheck + test + build"

    $webApps = @()
    foreach ($app in @("apps\worker", "apps\admin")) {
        $pkg = Join-Path $RepoRoot (Join-Path $app "package.json")
        if (Test-Path $pkg) { $webApps += $app }
    }

    if ($webApps.Count -eq 0) {
        Write-Host "[skip] apps/ 下尚无前端工程（P0-8 落地后自动启用）" -ForegroundColor Yellow
    }
    else {
        $pnpm = Get-Command pnpm -ErrorAction SilentlyContinue
        if (-not $pnpm) {
            Write-Host "[FAIL] 未找到 pnpm（corepack enable 或 npm i -g pnpm@9）" -ForegroundColor Red
            [void]$failures.Add("pnpm 缺失")
        }
        else {
            Invoke-Step "pnpm lint"      $RepoRoot { & pnpm -r --if-present run lint }
            Invoke-Step "pnpm typecheck" $RepoRoot { & pnpm -r --if-present run typecheck }
            Invoke-Step "pnpm test"      $RepoRoot { & pnpm -r --if-present run test }
            Invoke-Step "pnpm build"     $RepoRoot { & pnpm -r --if-present run build }
        }
    }
}

# ---------------------------------------------------------------- 汇总
Write-Section "结果"
if ($failures.Count -eq 0) {
    Write-Host "全部通过 ✅" -ForegroundColor Green
    exit 0
}

Write-Host "失败项：" -ForegroundColor Red
foreach ($f in $failures) { Write-Host "  - $f" -ForegroundColor Red }
exit 1
