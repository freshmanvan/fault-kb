<#
.SYNOPSIS
    安全提交：把提交信息先写文件再交给 git，避免中文/引号/多行被终端吃掉。

.DESCRIPTION
    Windows 上直接用 `git commit -m "长中文信息"` 时，某些终端（Git Bash 的 UCRT64、
   VS Code 集成终端的历史版本）会把信息截断、吞掉引号，甚至产生「空信息提交」。
   本脚本改为：校验信息 → 写入临时 UTF-8 文件 → `git commit -F <文件>`，从根本上避免。

    本文件必须保存为 UTF-8 with BOM。

.PARAMETER Message
    提交信息，必须符合 <type>(<scope>): <subject>

.PARAMETER All
    提交前先执行 `git add -A`

.PARAMETER Amend
    修订上一次提交（不新增提交）

.PARAMETER Push
    提交成功后推送到 origin 当前分支

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File scripts\commit.ps1 -Message "feat(I0-5): 实现 /capabilities 能力探测" -All

.EXAMPLE
    powershell -File scripts\commit.ps1 "chore: 统一脚本行尾为 LF" -All -Push
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true, Position = 0)]
    [string]$Message,

    [switch]$All,
    [switch]$Amend,
    [switch]$Push
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot

function Resolve-Git {
    $cmd = Get-Command git -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    foreach ($p in @(
            'D:\Git\cmd\git.exe',
            'C:\Program Files\Git\cmd\git.exe',
            'C:\Program Files (x86)\Git\cmd\git.exe',
            (Join-Path $env:LOCALAPPDATA 'Programs\Git\cmd\git.exe')
        )) {
        if (Test-Path $p) { return $p }
    }
    return $null
}

$git = Resolve-Git
if (-not $git) {
    Write-Host "[FAIL] 未找到 git：既不在 PATH，也不在常见安装路径" -ForegroundColor Red
    Write-Host "       请把 Git 的 cmd 目录加入 PATH（本机为 D:\Git\cmd）" -ForegroundColor Yellow
    exit 1
}

$pattern = '^(feat|fix|refactor|test|docs|chore|perf|style|build|ci)(\([A-Za-z0-9_.\-,/]+\))?: .+'

$msg = $Message.Trim()
if ([string]::IsNullOrWhiteSpace($msg)) {
    Write-Host "[FAIL] 提交信息不能为空" -ForegroundColor Red
    exit 1
}
if ($msg -notmatch $pattern) {
    Write-Host "[FAIL] 提交信息不符合规范：$msg" -ForegroundColor Red
    Write-Host "       要求：<type>(<scope>): <subject>" -ForegroundColor Yellow
    Write-Host "       type ∈ feat|fix|refactor|test|docs|chore|perf|style|build|ci" -ForegroundColor Yellow
    Write-Host "       例：feat(I0-5): 实现 /capabilities 能力探测" -ForegroundColor Yellow
    exit 1
}

Push-Location $RepoRoot
$tmp = $null
try {
    if ($All) {
        & $git add -A
        if ($LASTEXITCODE -ne 0) { Write-Host "[FAIL] git add 失败" -ForegroundColor Red; exit 1 }
    }

    if (-not $Amend) {
        $staged = & $git diff --cached --name-only
        if (-not $staged) {
            Write-Host "[FAIL] 没有待提交的改动（用 -All 暂存全部，或先 git add）" -ForegroundColor Red
            exit 1
        }
    }

    # 关键：写文件再 -F，规避终端吞字符（注意变量名不用 $args，它是 PowerShell 自动变量）
    $tmp = Join-Path $env:TEMP ("kb-commit-msg-" + [guid]::NewGuid().ToString("N") + ".txt")
    [System.IO.File]::WriteAllText($tmp, $msg + "`n", (New-Object System.Text.UTF8Encoding($false)))

    $commitArgs = @("commit", "-F", $tmp)
    if ($Amend) { $commitArgs += "--amend" }

    & $git @commitArgs
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[FAIL] git commit 失败（可能被 commit-msg 钩子拦截）" -ForegroundColor Red
        exit 1
    }

    & $git log --oneline -1

    if ($Push) {
        $branch = (& $git rev-parse --abbrev-ref HEAD).Trim()
        Write-Host ""
        Write-Host "推送到 origin/$branch ..." -ForegroundColor DarkGray
        & $git push origin $branch
        if ($LASTEXITCODE -ne 0) { Write-Host "[FAIL] push 失败" -ForegroundColor Red; exit 1 }
    }
}
finally {
    if ($tmp -and (Test-Path $tmp)) { Remove-Item $tmp -Force -ErrorAction SilentlyContinue }
    Pop-Location
}
