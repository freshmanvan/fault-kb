# fault-kb · 故障分析知识库系统（monorepo）

> 配套设计：《故障分析知识库系统设计方案.md》v1.5 ｜ 实施计划：《故障分析知识库系统·项目实施计划表.md》v1.4
> 当前阶段：**P0-1 仓库与 CI**（后端先行；双前端在 P0-8 落地）

---

## 1. 这是什么

一个面向现场作业人员的"故障问答 → 现场验证 → 管理员判定 → 知识沉淀"闭环系统。
本仓库是 **monorepo**，包含后端服务、双前端与共享包。

```
fault-kb/
├─ services/
│  └─ api/                  # FastAPI 后端（Python 3.13）
├─ apps/
│  ├─ worker/               # 工人端（Vue3 + Vant，移动优先）—— P0-8 落地
│  └─ admin/                # 管理端（Vue3 + Element Plus，桌面优先）—— P0-8 落地
├─ packages/                # 共享 TS 包（types / api-client）—— P0-8 落地
├─ scripts/                 # PowerShell 脚本（门禁 / 启动 / 固化清单）
├─ .github/workflows/ci.yml # GitHub Actions
└─ deployment.lock.example  # 部署固化清单样例（"装完即冻结"的核对依据）
```

> **为什么是 monorepo**：1 后端 + 1 前端的小团队，接口字段每天在变，openapi 类型生成、联调、CI 都要一条流水线；跨仓 PR 在早期只会增加摩擦。

---

## 2. 环境要求（Windows）

| 工具 | 版本 | 说明 |
|---|---|---|
| **Git** | 最新 | 已装（`D:\Git\cmd\git.exe`），但**不在系统 PATH** —— 见下方"已知环境问题"第 1 条 |
| **Python** | **3.12.x** | 已具备（独立安装的 3.12.8）。基线定为 3.12：wheel 覆盖更全，3.13 的坑留到二期再评估 |
| **Node.js** | 20 / 22 / 24 LTS | 已具备（v24.20.0） |
| **pnpm** | **12.x** | 已具备（12.26.0）；根 `package.json` 的 `packageManager` 已对齐 |
| PowerShell | 5.1 即可（脚本按 5.1 兼容编写） | pwsh 7 可选 |

**不需要**：Docker / Docker Desktop / WSL2 / Kubernetes。

> 原因见设计文档 14.1-W：部署主线为 Windows 原生服务（Plan A），交付单元是「venv + dist + 启动脚本 + `deployment.lock`」，不是镜像；且 Docker Desktop 在企业规模超阈值时需付费订阅。**只有在决定走 Plan B（WSL2 + docker-ce）时才需要容器，且不是 Docker Desktop。**

---

## 3. 首次初始化（约 5 分钟）

```powershell
# 0) 装 Git 后，在仓库根目录执行
git init
git branch -M main
```

### 3.1 建虚拟环境（三选一，见下方"已知环境问题"）

> 📍 **约定：虚拟环境放在仓库根 `D:\知识库\fault-kb\.venv`**（monorepo 共用一个）。脚本会自动查找"仓库根 `.venv`"，也兼容 `services\api\.venv`。
> ⚠️ venv **不能移动或复制**（`Scripts/python.exe` 与 `pyvenv.cfg` 写死路径），位置错了只能删掉重建。

| 路线 | 命令（在**仓库根**执行） | 适用 |
|---|---|---|
| **A. virtualenv**（推荐） | `python -m pip install virtualenv`<br>`python -m virtualenv .venv --python 3.12` | `python -m venv` 失败时的通用解法 |
| B. uv（最快，带锁） | `python -m pip install uv`<br>`uv venv .venv --python 3.12` | 想用 `uv.lock` 做精确锁定时 |
| C. conda 环境 | `conda create -n kb-api python=3.12 -y`<br>`conda activate kb-api` | 习惯 conda；此时脚本会自动用 PATH 里的 python |

### 3.2 装依赖并跑门禁

> 注意：`-e .` 必须在 **`services\api`** 目录下执行，但用的是**仓库根**的 venv 解释器。

```powershell
cd D:\知识库\fault-kb\services\api
..\..\.venv\Scripts\python.exe -m pip install -e ".[dev]"

cd D:\知识库\fault-kb
powershell -ExecutionPolicy Bypass -File scripts\check.ps1
```

`.[dev]` 会装上：`pytest` / `pytest-asyncio` / `httpx2`（starlette 1.x 的 TestClient 依赖它）/ `ruff`。

### 3.3 起服务

```powershell
cd D:\知识库\fault-kb
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000 --app-dir services\api
# 浏览器打开 http://127.0.0.1:8000/api/healthz
```

### 已知环境问题

| 现象 | 原因 | 处置 |
|---|---|---|
| **PowerShell / cmd 里 `git` 不是命令**（Git Bash 里却正常） | Git 装在 `D:\Git`，但 `D:\Git\cmd` 未加入系统 PATH；Git Bash 自己注入了路径 | 一次性加入用户 PATH（重开终端生效）：<br>`$old=[Environment]::GetEnvironmentVariable('Path','User'); [Environment]::SetEnvironmentVariable('Path',"$old;D:\Git\cmd",'User')` |
| `git commit` 报 `Author identity unknown` | 未配置提交身份 | `git config --global user.name "你的姓名"`<br>`git config --global user.email "you@example.com"` |
| **`git init` 建错目录**（如在 `C:\Users\<你>` 下执行） | 把整个用户目录变成了仓库 | `Remove-Item -Recurse -Force C:\Users\<你>\.git`，然后**在 `D:\知识库\fault-kb` 下**执行 `git init -b main` |
| `python -m venv` 报 `ensurepip ... returned non-zero exit status 1` | 某些环境下 `ensurepip` 内部要起子进程并接管 stdio，被杀/被拦时会失败（本机已复现，与路径中文无关） | 改用 **virtualenv**：`python -m pip install virtualenv` → `python -m virtualenv .venv --python 3.12`（**在 `services\api` 目录下执行**） |
| **改完 `.ps1` 后中文乱码 / 脚本报语法错** | Windows PowerShell 5.1 要求脚本为 **UTF-8 with BOM**，无 BOM 时按 ANSI 解析中文会炸 | 保存时选 "UTF-8 with BOM"；或执行：`$c=Get-Content -Raw -Encoding UTF8 x.ps1; [IO.File]::WriteAllText((Resolve-Path x.ps1),$c,(New-Object System.Text.UTF8Encoding($true)))` |
| `pip install` 卡住 / SSL 错误 | 内网或代理限制 PyPI | 配镜像：`pip config set global.index-url https://pypi.tuna.tsinghua.edu.cn/simple`；或另一台联网机 `pip download -d wheelhouse -e ".[dev]"` 后拷过来 `pip install --no-index --find-links wheelhouse -e ".[dev]"` |
| `nvidia-smi` 不是命令 | 驱动未装或不在 PATH | 装 NVIDIA 驱动后重启；`gen-deployment-lock.ps1` 会自动跳过该项 |

---

## 4. 本地门禁与 CI

| 入口 | 命令 | 覆盖 |
|---|---|---|
| 本地一键门禁 | `powershell -ExecutionPolicy Bypass -File scripts\check.ps1` | ruff check / ruff format --check / pytest |
| 单独跑测试 | `services\api\.venv\Scripts\python.exe -m pytest` | 单测 |
| 生成固化清单 | `powershell -File scripts\gen-deployment-lock.ps1` | 环境版本快照 |
| CI | `.github/workflows/ci.yml` | api 在 **ubuntu + windows** 双跑；web 在 apps 就绪后自动启用 |

**为什么要 windows 也跑一遍**：路径分隔符、文件编码、长路径、`\r\n` 这类问题只有 Windows 上才暴露，而部署目标正是 Windows。

---

## 5. 分支策略（trunk-based）

- `main` 常绿：**保护分支**，禁止直接 push，必须走 PR + 1 次通过检查。
- **短命分支**：`feat/<task-id>-<slug>`（如 `feat/p0-1-repo-ci`）、`fix/<slug>`、`chore/<slug>`；生命周期 ≤ 3 天，避免长期分叉。
- **提交信息**：`<type>(<scope>): <subject>`，type ∈ feat/fix/refactor/test/docs/chore/perf；scope 用任务号或模块（`api`/`rag`/`worker`/`admin`）。
- **标签即版本**：每个阶段结束打 tag（`v0.1.0-p0`、`v0.2.0-p1`…）。因为系统"装完即冻结"，**tag + `deployment.lock` 就是交付身份**。
- **发布检查**：打 tag 前必须本地门禁绿 + CI 绿；tag 后生成 `deployment.lock` 并归档。

---

## 6. P0-1 验收清单

- [ ] 仓库可 `git init` 并推送到远端；`main` 已保护
- [ ] `services/api` 可创建 venv、安装依赖（`pip install -e ".[dev]"` 成功）
- [ ] `ruff check` 与 `ruff format --check` 通过
- [ ] `pytest` 通过（当前 1 个健康检查用例）
- [ ] `scripts/check.ps1` 一键跑通并返回 0
- [ ] `GET /healthz` 返回 `{status, env, version, vision_fallback_mode}`
- [ ] CI 三路绿：api(ubuntu)、api(windows)、prep
- [ ] `deployment.lock.example` 已提供，`gen-deployment-lock.ps1` 可生成实清单
- [ ] README 的分支策略与验收清单已对齐团队

> 后续任务（本阶段不在此仓实现）：P0-2 运行时骨架、P0-6 DB schema、P0-8 双前端、P0-10 GPU 基准、P0-11 Windows 组件替换、P0-12 VLM 开关。

---

## 7. 约定

- **配置不硬编码**：所有可变项走 `services/api/app/core/config.py`（pydantic-settings + `.env`），阈值 / 模型名 / 开关一律进配置。
- **`vision.fallback.mode`**（设计 3.4(2)）默认 `off`：开发期 API 稳定可得，省 2.5GB 显存；生产由 `supports_vision` 探测结果决定。
- **不提交**：`.venv/`、`node_modules/`、`.env`、`data/`、模型权重。
- **提交**：`deployment.lock`（每次部署后更新）、`uv.lock` / `pnpm-lock.yaml`。
