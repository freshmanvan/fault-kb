# P0-1 · 仓库与 CI —— 交付报告

> ⚠️ **任务编号已被取代**：《实施计划表 v2.0》改用迭代 I0~I8。本文件保留为仓库/CI/门禁建立过程的记录，结论仍然有效。

> 日期：2026-12-08 ｜ 对应设计 v1.5 / 计划表 P0-1 ｜ 更新：环境配置后复检

## 0. 环境复检结果（最新）

| 检查项 | 状态 |
|---|---|
| git 可在 PowerShell 调用 | ✅ `D:\Git\cmd` 已进 PATH（2.56.1.windows.2） |
| git 提交身份 | ✅ `freshmanvan / 2771214322@qq.com` |
| 误建的 `C:\Users\27712\.git` | ✅ 已删除 |
| 仓库位置 / 分支 | ✅ `D:/知识库/fault-kb`，`main` |
| 首次提交 | ❌ 0 commit（25 个文件待提交） |
| 远程仓库 | ❌ 未配置 `remote`（VS Code 登录 GitHub ≠ 已绑定仓库） |
| 虚拟环境 | ✅ 仓库根 `.venv`（Python 3.12.8 / virtualenv 20.31.2） |
| venv 内依赖 | ⚠️ 有 fastapi 0.165.2 / starlette 1.10 / pydantic 2.14.4 / pytest 9.2 / pydantic-settings 2.16.4；**缺 ruff / httpx2 / pytest-asyncio** |
| node / pnpm | ✅ v24.20.0 / 12.26.0 |

> **续跑一条命令即可补齐**：
> ```powershell
> cd D:\知识库\fault-kb\services\api
> ..\..\.venv\Scripts\python.exe -m pip install -e ".[dev]"
> ```

---

## 1. 已完成

| 项 | 状态 | 证据 |
|---|---|---|
| monorepo 结构（api / worker / admin / packages / scripts / ci） | ✅ | 目录树见下 |
| 后端工程可被 lint / format 检查 | ✅ | `ruff check` 与 `ruff format --check` 均通过（在系统解释器下验证） |
| 后端代码语法正确 | ✅ | `python -m compileall app tests` 通过 |
| 本地一键门禁脚本 | ✅ | `scripts/check.ps1` 跑通；缺依赖时给出可执行修复命令（exit 2） |
| 固化清单生成脚本 | ✅ | `scripts/gen-deployment-lock.ps1` 实跑通过，已输出环境快照 |
| CI 流水线 | ✅ | `.github/workflows/ci.yml`：api 在 ubuntu+windows 双跑；web 在前端就绪后自动启用；打 tag 出 `deployment.lock` |
| 分支策略 | ✅ | README 第 5 节（trunk-based + 短分支 + tag 即版本） |
| 两种仓库形态取舍记录 | ✅ | README 第 1 节（选 monorepo 的理由） |

## 2. 尚未能在此环境完成（需你在本机执行）

| 项 | 卡点 | 你的操作 |
|---|---|---|
| ~~`git init`~~ | ✅ **已在本目录初始化**（`main` 分支，25 个文件待首次提交）；但 `C:\Users\27712\.git` 是你误建的，**它在工作区外我删不了** | 删除误建的仓库：`Remove-Item -Recurse -Force C:\Users\27712\.git` |
| git 在 cmd/PowerShell 里不可用 | Git 装在 `D:\Git`，未加入 PATH（Git Bash 能用只是它自己注入了路径） | `$old=[Environment]::GetEnvironmentVariable('Path','User'); [Environment]::SetEnvironmentVariable('Path',"$old;D:\Git\cmd",'User')`，重开终端 |
| git 提交身份为空 | 未配置 | `git config --global user.name "..."` / `user.email "..."` |
| 建 venv | 本环境 `venv`/`ensurepip` 无法完成（子进程 stdio 受限，非路径问题）；你之前建的 `D:\知识库\.venv` **位置错了**（已删除） | 在 `services\api` 下重建：`python -m pip install virtualenv` → `python -m virtualenv .venv --python 3.12` |
| `pip install -e ".[dev]"` | 当前 Shell **无法访问 PyPI** | 在能联网的环境执行；内网则配镜像或离线 wheelhouse |
| `pytest` 实际跑绿 | 依赖未装 | 装完依赖后 `scripts\check.ps1` 应输出"全部通过 ✅" |
| CI 三路绿 | 需先推到 GitHub | 推上去即可，无需改配置 |

## 3. 交付物清单

```
fault-kb/
├─ README.md                      # 初始化 / 门禁 / 分支策略 / 已知环境问题
├─ .gitignore  .gitattributes  .editorconfig
├─ package.json  pnpm-workspace.yaml
├─ deployment.lock.example        # 固化清单样例
├─ scripts/
│  ├─ check.ps1                   # 本地门禁（PS 5.1 兼容，UTF-8 BOM）
│  └─ gen-deployment-lock.ps1     # 环境快照生成
├─ .github/workflows/ci.yml
├─ services/api/
│  ├─ pyproject.toml              # 依赖 + ruff + pytest 配置
│  ├─ .python-version  .env.example
│  ├─ app/{__init__,main}.py
│  ├─ app/core/{__init__,config}.py       # pydantic-settings，含 vision_fallback_mode
│  ├─ app/api/{__init__}.py + routes/{__init__,health}.py
│  └─ tests/{conftest,test_health}.py     # 2 个用例
├─ apps/worker/README.md          # P0-8 占位（出现 package.json 即自动纳入门禁）
├─ apps/admin/README.md           # 同上
└─ docs/p0-1-report.md            # 本文件
```

## 4. 验收自测步骤（你这边执行）

```powershell
# 1) 装 Git 后
git init; git branch -M main

# 2) 建 venv（选一条）
cd services\api
python -m pip install virtualenv
python -m virtualenv .venv --python 3.13
python -m venv --help > $null   # 若上面仍失败，改走 uv：python -m pip install uv; uv venv .venv

# 3) 装依赖
.\.venv\Scripts\python.exe -m pip install -U pip
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"

# 4) 门禁
cd ..\..
powershell -ExecutionPolicy Bypass -File scripts\check.ps1
#   期望输出：API 三项 PASS → WEB skip → "全部通过 ✅"

# 5) 起服务验证 /healthz
services\api\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000 --app-dir services\api
#   GET http://127.0.0.1:8000/api/healthz
#   期望：{"status":"ok","env":"dev","version":"0.1.0","vision_fallback_mode":"off"}

# 6) 生成固化清单
powershell -ExecutionPolicy Bypass -File scripts\gen-deployment-lock.ps1
```

## 5. 本阶段发现的两个环境坑（已写入 README）

1. **Anaconda 的 `ensurepip` 损坏**：`python -m venv` 必然失败（ASCII 路径下同样复现）。→ 改用 `virtualenv` 或 `uv`。
2. **PowerShell 5.1 要求 `.ps1` 为 UTF-8 with BOM**：无 BOM 时按 ANSI 解析中文，脚本会报"字符串缺少终止符"等诡异语法错。本次两个脚本已按 BOM 保存。**后人改脚本必须保持 BOM**。

## 6. 下一步（按计划表顺序）

- **P0-2**：运行时骨架（Plan A 原生化：Postgres / Memurai / MinIO / Caddy / 推理服务 + NSSM 服务化）
- **P0-3/P0-4**：统一 API 能力探测 + LLM 网关骨架
- **P0-6**：DB schema 与迁移（含 `chat_round` 轮次契约）
- **P0-10 / P0-11 / P0-12**：GPU 三卡基准 / Windows 组件替换 / VLM 开关
