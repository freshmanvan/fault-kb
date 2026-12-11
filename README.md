# fault-kb · 智能诊断故障知识库系统（monorepo）

> **方案基线**：《智能诊断故障知识库系统·最终实施方案 v2.0》与《实施计划表 v2.0》（位于 `D:\知识库`）
> 本仓库按方案第 9 章 **API 契约**实现（契约以 `apps/src/api/types.ts` 为准），按计划表 **I0~I8 迭代**推进
> 当前阶段：I0 环境与契约冻结

---

## 1. 这是什么

面向商检测试场景的"故障知识库 + 智能诊断 + 反馈闭环"系统。
本仓库是 **monorepo**：一个后端服务 + 一个前端工作台。

```
fault-kb/
├─ services/
│  └─ api/                  # FastAPI 后端（Python 3.12）
├─ apps/                    # ★ 前端工作台（Vue3 + Element Plus）
│  ├─ src/api/              # ★ API 契约的权威来源（types.ts / index.ts）
│  ├─ src/views/            # 诊断 / 案例 / 审核 / 看板 / 导入 / 知识库 / 岗位标准 / 点检
│  └─ dist/                 # 构建产物（不入库）
├─ scripts/                 # PowerShell 脚本（门禁 / 依赖检查 / 固化清单）
├─ .github/workflows/ci.yml # GitHub Actions
└─ deployment.lock.example  # 部署固化清单样例（"装完即冻结"的核对依据）
```

> **前端已对接生产需求，视为不可改动**：任何接口差异一律**改后端适配前端**，不改前端。
> **为什么是 monorepo**：前后端接口字段每天在变，联调与 CI 走一条流水线，跨仓 PR 在早期只会增加摩擦。

---

## 2. 环境要求（Windows）

| 工具 | 版本 | 说明 |
|---|---|---|
| **Git** | 最新 | 已装（`D:\Git\cmd`，已加入 PATH） |
| **Python** | **3.12.x** | 已具备（独立安装的 3.12.8）。基线定为 3.12：wheel 覆盖更全 |
| **Node.js** | 20 / 22 / 24 LTS | 已具备（v24.20.0） |
| **npm** | 随 Node 提供 | 前端用 **npm**（`apps/package-lock.json` 锁定）；**项目不依赖 pnpm** |
| PowerShell | 5.1 即可（脚本按 5.1 兼容编写） | 改脚本必须存为 UTF-8 with BOM |

**不需要**：Docker / Docker Desktop / WSL2 / Kubernetes / Redis / OpenSearch。

> 部署主线为 **Windows 原生服务**，交付单元是「venv + dist + 启动脚本 + `deployment.lock`」，不是镜像。
> **MVP 只依赖 PostgreSQL**（向量 + 全文 + 业务同库）；MinIO / OpenSearch / Redis 均为**可选升级项**，见方案第 2.4 节「分级降级矩阵」。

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
| **`alembic`/应用报 `ImportError: no pq wrapper available`**（`couldn't import psycopg 'python' implementation: libpq library not found`） | 装了 `psycopg` 但**没装 binary 版**，纯 Python 实现找不到 `libpq.dll` | ① **推荐**：`pip install --upgrade "psycopg[binary]>=3.2"`（自带 libpq，不依赖系统）；② 备选：把 `D:\PostgreSQL\16\bin` 加入 PATH（该目录下有 `libpq.dll`） |
| `alembic` 报 `Target database is not up to date` / 表已存在 | 之前手动建过表，或重复跑了迁移 | `alembic stamp head` 标记已应用，或 `downgrade base` 清空后重来 |
| **`password authentication failed for user "kb"`** | `.env` 里还是占位密码，或忘了 `db-init.ps1` 生成的随机密码 | `powershell -File scripts\set-db-password.ps1 -Password "新密码" -ResetRole`（重设库里密码 → 同步写 `.env` → 实测连接） |

---

## 4. 本地门禁与 CI

| 入口 | 命令 | 覆盖 |
|---|---|---|
| 本地一键门禁 | `powershell -ExecutionPolicy Bypass -File scripts\check.ps1` | 后端 ruff + pytest；前端 build（含 `vue-tsc` 类型检查）+ vitest |
| 后端测试 | `.\.venv\Scripts\python.exe -m pytest`（在 `services\api` 下） | 单测 |
| 前端构建 | `npm --prefix apps run build` | `vue-tsc --noEmit && vite build` → `apps/dist/` |
| 前端测试 | `npm --prefix apps run test` | `vitest run` |
| **依赖连通性** | `powershell -ExecutionPolicy Bypass -File scripts\services-status.ps1` | 端口探活 + 网关与 API 一致性（I0 的 DoD） |
| **契约比对** | `.\.venv\Scripts\python.exe scripts\api_contract_diff.py` | OpenAPI ↔ 前端 TS 逐字段比对，产出 `docs/api-contract-diff.md` |
| 生成固化清单 | `powershell -File scripts\gen-deployment-lock.ps1` | 环境版本快照 |
| CI | `.github/workflows/ci.yml` | api 在 **ubuntu + windows** 双跑；web 用 `npm --prefix apps` |

> 前端**没有 lint 脚本**（只有 dev/build/test），所以门禁与 CI 都**不跑 lint**；类型检查由 `build` 里的 `vue-tsc --noEmit` 覆盖。

**运行时依赖安装**（PostgreSQL + MinIO + Caddy + NSSM 服务化）见 [`docs/p0-2-runbook.md`](docs/p0-2-runbook.md)。

### 数据库初始化（I0-1）

```powershell
# 一条命令：建角色 kb → 建库 kb → 装 vector/pg_trgm/ltree → 自检
powershell -ExecutionPolicy Bypass -File scripts\db-init.ps1

# 顺带做参数调优（shared_buffers 等，改完需重启服务）
powershell -ExecutionPolicy Bypass -File scripts\db-init.ps1 -Tuning
```

### 数据库口令（认证失败时用）

```powershell
# 重设 kb 角色密码 → 同步写 services\api\.env → 用 psycopg 实测连接
powershell -ExecutionPolicy Bypass -File scripts\set-db-password.ps1 -Password "KbDev_2026_ChangeMe" -ResetRole

# 已知密码、只想写 .env（不改库）
powershell -File scripts\set-db-password.ps1 -Password "已有密码"
```

> `.env` 查找顺序：`services\api\.env`（推荐）→ `<当前工作目录>\.env`。
> 因此从仓库根启动服务也能读到 `services\api\.env`，不必把文件复制来复制去。

### 表结构迁移（I1-1）

```powershell
cd services\api

# 1) 装数据层依赖（sqlalchemy / psycopg / pgvector / alembic）
..\..\.venv\Scripts\python.exe -m pip install -e ".[dev]"

# 2) 建全部表（30 张，模型见 app/db/models/）
..\..\.venv\Scripts\python.exe -m alembic upgrade head

# 3) 查看版本 / 回滚
..\..\.venv\Scripts\python.exe -m alembic current
..\..\.venv\Scripts\python.exe -m alembic downgrade -1

# 4) 改完模型后生成增量迁移（必须 review 后再 upgrade）
..\..\.venv\Scripts\python.exe -m alembic revision --autogenerate -m "add xxx"
```

### 种子数据与登录（I1-2 / I1-3）

```powershell
# 1) 灌种子数据（幂等）：演示账号 + 配置阈值 + 预警规则 + 字典 + 示例设备
powershell -ExecutionPolicy Bypass -File scripts\seed.ps1

# 2) 重设演示账号密码
powershell -File scripts\seed.ps1 -Password "Kb@2026Demo" -ResetPassword
```

**演示账号**（密码默认 `Kb@123456`，可用 `KB_SEED_PASSWORD` 覆盖）：

| 账号 | 角色 | 说明 |
|---|---|---|
| `worker01` | employee | 一线：诊断 / 案例 / 导入 / 知识库 / 岗位标准 / 点检 |
| `manager01` | manager | 管理：以上全部 + 反馈审核 + 运营看板 |

**接口自测**：

```powershell
# 登录拿 token（PowerShell 5.1 注意用 UTF-8 编码 body）
$body = @{ username='worker01'; password='Kb@123456' } | ConvertTo-Json
$login = Invoke-RestMethod -Uri 'http://127.0.0.1:8000/api/v1/auth/login' -Method Post -Body $body -ContentType 'application/json; charset=utf-8'

# 当前用户
Invoke-RestMethod -Uri 'http://127.0.0.1:8000/api/v1/auth/me' -Headers @{ Authorization = "Bearer $($login.access_token)" }

# RBAC 自检：employee 调管理接口应 403，manager 应 200
Invoke-RestMethod -Uri 'http://127.0.0.1:8000/api/v1/admin/whoami' -Headers @{ Authorization = "Bearer $($login.access_token)" }
```

**前端联调**：`npm --prefix apps run dev` → `http://127.0.0.1:5173` → 用 `worker01 / Kb@123456` 登录。
前端 `baseURL` 默认 `/api/v1`，Vite 已把 `/api` 代理到 `127.0.0.1:8000`，无需额外配置。

> **测试分两档**：默认跑纯单元测试（无 DB）；要跑认证集成测试（含 RBAC）：
> ```powershell
> $env:KB_TEST_WITH_DB='1'; .\.venv\Scripts\python.exe -m pytest -q
> ```
> ⚠️ **纪律**：首个迁移 `0001_initial_schema` 用 `Base.metadata.create_all()` 建表（表结构只写在模型里，单一事实来源）；
> **此后的任何结构变更都必须是显式增量迁移**，不能再往 0001 里追加，否则线上库不会变。

脚本会：自动探测 `psql`（注册表 → 常见路径 → PATH）→ 交互式输入 `postgres` 密码 → 生成 24 位强密码给角色 `kb` → 执行 `db\init\` 下的 SQL → 最后打印一行 `KB_DATABASE_URL` 供写入 `services\api\.env`。

也可单独跑某个 SQL（注意：**PowerShell 里执行带引号的路径必须用调用运算符 `&`**）：

```powershell
$psql  = 'D:\PostgreSQL\16\bin\psql.exe'   # 按你的安装路径调整
$dbPwd = 'KbDev_2026_ChangeMe'             # 换成你的强密码（不要用 <> 包裹）

& $psql -U postgres -d postgres -v "kb_password=$dbPwd" -f db\init\001_role_and_db.sql
& $psql -U postgres -d kb -f db\init\002_extensions.sql
& $psql -U postgres -d kb -f db\init\099_verify.sql
```

> 常见错误：`'D:\...\psql.exe' -U postgres`（**漏了 `&`**）会报"表达式或语句中包含意外的标记 -U"；
> 用 `<>` 包裹占位符也会报错（`<` 是 PowerShell 保留字符）。
>
> **中文乱码**：psql 在 Windows 上按 `client_encoding` 切换控制台代码页，默认跟随系统 GBK，
> 与 `chcp 65001` 的 UTF-8 终端冲突。**推荐直接用包装脚本**（见下），它一次性把终端、psql 客户端编码对齐并在结束时还原。

### psql 中文乱码的彻底解决

乱码有**三个**独立来源，只修前两个仍会看到残留乱码：

| # | 来源 | 决定什么 | 修法 |
|---|---|---|---|
| 1 | `client_encoding` | 查询结果、消息**正文**的字节编码 | `$env:PGCLIENTENCODING = 'UTF8'` |
| 2 | 控制台代码页 / `[Console]::OutputEncoding` | 终端按什么编码**解码** | `chcp 65001` + `[Console]::OutputEncoding = UTF8` |
| 3 | **服务器 `lc_messages`** | 服务器发回的**消息是否本地化为中文** | `SET lc_messages='C'` 或 `ALTER SYSTEM SET lc_messages='C'` |

第 3 点最容易被忽略：`错误: 参数 ... 的值无效` 这类文本是 **PostgreSQL 服务器**生成的，客户端编码设对了它依然是中文，在编码来回转换时又错位。让服务器直接说英文（ASCII）才是真正根治。

**方案 A（推荐）：用包装脚本，三件事一次搞定**

```powershell
# 跑 SQL 文件
powershell -ExecutionPolicy Bypass -File scripts\pg.ps1 -File db\init\099_verify.sql
powershell -File scripts\pg.ps1 -Database postgres -File db\init\003_tuning.sql   # 调优脚本要连 postgres 库

# 跑内联 SQL
powershell -File scripts\pg.ps1 -Command "select extname, extversion from pg_extension;"

# 无参数运行会打印用法
```

脚本会：对齐终端与客户端编码 → 对超级用户附加 `PGOPTIONS=-c lc_messages=C`（服务器消息英文）→ 执行 → 全部还原。

**方案 B：永久生效（写进 `$PROFILE`）**

```powershell
chcp 65001 > $null
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$env:PGCLIENTENCODING = 'UTF8'
```

再让服务器也说英文（一次就好，进 `postgresql.conf`）：

```sql
ALTER SYSTEM SET lc_messages = 'C';
SELECT pg_reload_conf();
```

（`003_tuning.sql` 已经包含这一条。）

**方案 C：在 Git Bash 里跑 psql**（Git Bash 默认 UTF-8，最省心）

```bash
cd /d/知识库/fault-kb
PGCLIENTENCODING=UTF8 /d/PostgreSQL/16/bin/psql.exe -U postgres -d kb -f db/init/099_verify.sql
```
> 注意：**连接前的错误**（如"密码认证失败"）走的是服务器启动握手前消息，不受 `lc_messages` 影响，可能仍是中文——但正文编码已正确，显示不会乱码。

> 另注：`db\init\*.sql` 里的 `\echo` 已全部改为纯 ASCII，即使编码没配好，脚本自身的标题也不会乱码。

**为什么要 windows 也跑一遍**：路径分隔符、文件编码、长路径、`\r\n` 这类问题只有 Windows 上才暴露，而部署目标正是 Windows。

---

## 5. 分支策略（trunk-based）

- `main` 常绿：**保护分支**，禁止直接 push，必须走 PR + 1 次通过检查。
- **短命分支**：`feat/<task-id>-<slug>`（如 `feat/I0-5-capabilities`）、`fix/<slug>`、`chore/<slug>`；生命周期 ≤ 3 天，避免长期分叉。
- **提交信息**：`<type>(<scope>): <subject>`，type ∈ feat/fix/refactor/test/docs/chore/perf/style/build/ci；scope 用**迭代任务号或模块**（`I0-5`、`api`、`kb`、`diagnose`、`web`）。
- **提交方式（推荐用脚本）**：Windows 终端有时会吞掉中文/引号，产生「空信息提交」。用脚本提交可根除：

  ```powershell
  powershell -ExecutionPolicy Bypass -File scripts\commit.ps1 "feat(I0-5): 实现 /capabilities 能力探测" -All
  powershell -File scripts\commit.ps1 "chore: 统一脚本行尾为 LF" -All -Push
  ```

  它先校验格式与空值，再把信息写入临时 UTF-8 文件并用 `git commit -F` 提交（不走 `-m`）。
- **可选：提交钩子**（拦截空信息/不合规格式，**默认不启用**）

  ```powershell
  powershell -ExecutionPolicy Bypass -File scripts\install-hooks.ps1

  # 立刻验证：这条应被拒绝（输出 [commit-msg] ✗ ...）
  git commit --allow-empty -m "随便写点什么"

  # 若钩子在你的终端里跑不起来（导致所有提交失败），一条命令关掉：
  git config --unset core.hooksPath
  ```
- **标签即版本**：每个迭代结束打 tag（`v0.1.0-i1`、`v0.2.0-i2`…）。因为系统"装完即冻结"，**tag + `deployment.lock` 就是交付身份**。
- **发布检查**：打 tag 前必须本地门禁绿 + CI 绿；tag 后生成 `deployment.lock` 并归档。

---

## 6. 当前验收清单（I0 环境与契约冻结）

- [x] monorepo 结构就绪（`services/api` + `apps`），前端代码零改动
- [x] 本地门禁 `scripts/check.ps1` 可跑通（后端 ruff+pytest、前端 build+test）
- [x] CI 三路：prep / api(ubuntu) / api(windows)，web 自动启用
- [x] `deployment.lock` 生成脚本可用
- [x] 后端路由前缀已对齐前端：`/api/v1/*`
- [x] **统一错误响应 + `X-Request-ID` 贯穿**（I0-4）
- [x] **`GET /api/v1/capabilities` 返回降级矩阵**（I0-5）：无向量服务时自动 `KEYWORD_ONLY`，`messages` 给出人话原因
- [x] PostgreSQL 16 + **pgvector** + `pg_trgm`/`ltree` 装好并调优（I0-1）
- [ ] MinIO 三桶 `raw/thumb/export`（I0-2，**可后置到 I2 之前**；当前 `storage_mode=LOCAL`）
- [ ] Caddy 反代 `/api/*` → 8000（I0-3）
- [x] OpenAPI 与 `apps/src/api/types.ts` 差异表（I0-6）→ `docs/api-contract-diff.md`（35 端点 / 1 已对齐 / 0 阻断差异）
- [ ] 全部服务 NSSM 注册 + 整机重启自启（I0-7）
- [x] **Alembic 建表 30 张 + 结构测试**（I1-1）
- [x] **种子数据**（I1-2）：演示账号 / 阈值 / 预警规则 / 字典
- [x] **`POST /auth/login` + `GET /auth/me`**（I1-3）：scrypt 口令 + HS256 JWT
- [x] **RBAC**（I1-4）：employee 调管理接口返回 403

> 后续迭代见《实施计划表 v2.0》I0~I8。

---

## 7. 约定

- **配置不硬编码**：所有可变项走 `services/api/app/core/config.py`（pydantic-settings + `.env`），阈值 / 模型名 / 开关一律进配置。
- **`vision.fallback.mode`**（方案 3.4）默认 `off`：开发期 API 稳定可得，省 2.5GB 显存；生产由 `/capabilities` 探测结果决定。
- **接口契约以 `apps/src/api/types.ts` 为准**：字段名、类型、可空性不一致时**改后端**。
- **不提交**：`.venv/`、`node_modules/`、`apps/dist/`、`.env`、`data/`、模型权重。
- **提交**：`deployment.lock`（每次部署后更新）、`apps/package-lock.json`、`uv.lock`（若用 uv）。

---

## 8. 文档

仓库内文档见 [`docs/README.md`](docs/README.md)；**方案与计划的两份 v2.0 正式文档位于 `D:\知识库`**。
