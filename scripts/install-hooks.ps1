<#
.SYNOPSIS
    启用仓库内 Git 钩子（.githooks）。

.DESCRIPTION
    把 core.hooksPath 指向仓库内的 .githooks 目录，无需往 .git/hooks 里拷文件。
    启用后：commit-msg 钩子会拦截「空提交信息」与「不符合 <type>(<scope>): <subject> 规范」的提交。
    本文件必须保存为 UTF-8 with BOM。

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File scripts\install-hooks.ps1
#>
[CmdletBinding()]
param()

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
Push-Location $RepoRoot
try {
    $git = Get-Command git -ErrorAction SilentlyContinue
    if (-not $git) {
        Write-Host "[FAIL] 未找到 git，请先把它加入 PATH" -ForegroundColor Red
        exit 1
    }

    & $git config core.hooksPath .githooks
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[FAIL] 设置 core.hooksPath 失败" -ForegroundColor Red
        exit 1
    }

    $hookPath = Join-Path $RepoRoot ".githooks\commit-msg"
    if (-not (Test-Path $hookPath)) {
        Write-Host "[warn] 未找到 .githooks\commit-msg" -ForegroundColor Yellow
    }
    else {
        # Git for Windows 用 sh 执行钩子；确保文件是 LF（不能是 CRLF，否则 sh 会报 $'\r': command not found）
        $bytes = [System.IO.File]::ReadAllBytes($hookPath)
        $hasCR = $false
        for ($i = 0; $i -lt $bytes.Length; $i++) {
            if ($bytes[$i] -eq 13) { $hasCR = $true; break }
        }
        if ($hasCR) {
            $text = [System.IO.File]::ReadAllText($hookPath)
            $text = $text -replace "`r`n", "`n"
            [System.IO.File]::WriteAllText($hookPath, $text, (New-Object System.Text.UTF8Encoding($false)))
            Write-Host "已把 .githooks/commit-msg 转成 LF 行尾" -ForegroundColor DarkGray
        }
    }

    Write-Host ""
    Write-Host "✓ 已启用仓库钩子：core.hooksPath = .githooks" -ForegroundColor Green
    Write-Host "  当前生效：" -ForegroundColor DarkGray
    & $git config --get core.hooksPath
    Write-Host ""
    Write-Host "验证（应被拒绝）：" -ForegroundColor DarkGray
    Write-Host '  git commit --allow-empty -m "随便写点什么"' -ForegroundColor DarkGray
}
finally {
    Pop-Location
}
