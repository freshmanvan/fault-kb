# 05 · 安装部署方法

> 目标环境：**Windows 10/11 单机、内网、无 Linux、无容器**
> 本文覆盖：装什么软件 → 装什么包 → 建什么库 → 怎么起服务 → 怎么注册为服务 → 怎么验收

---

## 1. 软件清单

### 必装

| 软件 | 版本 | 用途 | 校验命令 |
|---|---|---|---|
| **Git** | 最新 | 版本管理 | `git --version` |
| **Python** | **3.12.x** | 后端运行时 | `python --version` |
| **Node.js** | 20 / 22 / 24 LTS | 前端构建 | `node --version`（含 npm） |
| **PostgreSQL 16** | 16.x | 业务 + 向量 + 全文 | `psql --version` |
| **pgvector 扩展** | 0.8.x | 向量检索 | `select * from pg_available_extensions where name='vector';` |

### 可选（按 MVP 形态取舍）

| 软件 | 何时需要 | 不装的后果 |
|---|---|---|
| **MinIO** | 要对象存储（预签名 URL、`mc mirror` 备份） | `storage_mode=LOCAL`，文件落本地目录 |
| **Caddy 2** | 要 HTTPS + 双静态托管 + 反代 | 开发期直连 8000 端口即可 |
| **NSSM / WinSW** | 要注册 Windows 服务、开机自启 | 得手工起进程 |
| **NVIDIA 驱动 + CUDA** | 要本地 embed / rerank / OCR | `/capabilities` 报 `embedding=false`，退化为关键词检索 |

### 明确不需要

`Docker` / `Docker Desktop` / `WSL2` / `Redis` / `Memurai` / `Garnet` / `Celery` / `OpenSearch` / `K8s`

> 任务队列用 PostgreSQL `job` 表（`SKIP LOCKED`），缓存用 PG；MVP 只需一个数据库。

---

## 2. 安装步骤（从零到能登录）

### 2.1 克隆仓库

```powershell
git clone https://github.com/<你的账号>/fault-kb.git D:\知识库\fault-kb
cd D:\知识库\fault-kb
```

### 2.2 建 Python 虚拟环境（仓库根 `.venv`）

```powershell
# 若 python -m venv 失败（某些环境 ensurepip 受限），改用 virtualenv：
python -m pip install virtualenv
python -m virtualenv .venv --python 3.12

# 装后端依赖（含数据层：sqlalchemy / psycopg / pgvector / alembic）
cd services\api
..\..\.venv\Scripts\python.exe -m pip install -e ".[dev]"
cd ..\..
```

> ⚠️ `psycopg` 必须装 **binary** 版：`pip install --upgrade "psycopg[binary]>=3.2"`
> 缺它会报 `no pq wrapper available ... libpq library not found`。

### 2.3 装前端依赖

```powershell
npm --prefix apps ci        # 按 package-lock.json 精确安装
```

### 2.4 初始化数据库

```powershell
# ① 建角色 kb + 建库 kb + 装 vector/pg_trgm/ltree + 参数调优（幂等）
powershell -ExecutionPolicy Bypass -File scripts\db-init.ps1 -Tuning

# ② 若忘记/想重设密码，并写入 services\api\.env
powershell -File scripts\set-db-password.ps1 -Password "你的强密码" -ResetRole

# ③ 建全部 30 张表
cd services\api
..\..\.venv\Scripts\python.exe -m alembic upgrade head
cd ..\..

# ④ 灌种子数据（演示账号 / 阈值 / 字典 / 预警规则 / 示例设备）
powershell -File scripts\seed.ps1
```

**数据库初始化做了什么**

| 对象 | 内容 |
|---|---|
| 角色 | `kb`（登录角色，非超级用户） |
| 数据库 | `kb`（UTF8 + `LC_COLLATE/CTYPE=C`，Windows 上最稳） |
| 扩展 | `vector`（pgvector，须超级用户建）、`pg_trgm`、`ltree`、`uuid-ossp` |
| 表 | 30 张业务表（模型见 `services/api/app/db/models/`） |
| 参数 | `shared_buffers=8GB`（需重启）、`maintenance_work_mem=1900MB`、`work_mem=64MB`、`random_page_cost=1.1`、`effective_io_concurrency=0`（Windows 无 posix_fadvise）、`lc_messages='C'` |

> 详细 SQL 见 `db/init/001~003`、`099_verify.sql`；验证：`powershell -File scripts\pg.ps1 -File db\init\099_verify.sql`

### 2.5 配置 `.env`

```powershell
cd services\api
Copy-Item .env.example .env
# 至少设置：KB_DATABASE_URL（set-db-password.ps1 会自动写）、KB_JWT_SECRET（生产必改）
```

关键变量：

| 变量 | 默认 | 说明 |
|---|---|---|
| `KB_APP_ENV` | `dev` | `prod` 时不挂载占位接口、关闭 `/docs` |
| `KB_DATABASE_URL` | — | `postgresql+psycopg://kb:<密码>@127.0.0.1:5432/kb` |
| `KB_JWT_SECRET` | `dev-only-change-me-in-env` | **生产必须改**，泄露等于所有账号被冒用 |
| `KB_SEED_PASSWORD` | `Kb@123456` | 演示账号初始密码（仅 seed 用） |
| `KB_SEARCH_MODE` | `AUTO` | `AUTO/HYBRID/VECTOR/KEYWORD_ONLY` |
| `KB_STORAGE_MODE` | `MINIO` | `LOCAL / MINIO`；MINIO 不可用时自动降级 LOCAL 并写 `messages[]` |
| `KB_S3_ENDPOINT` / `KB_S3_ACCESS_KEY` / `KB_S3_SECRET_KEY` | — | 对象存储地址与凭据（见 3.2） |
| `KB_QUEUE_MODE` | `SYNC` | `SYNC / QUEUE` |
| `KB_LLM_BASE_URL` / `KB_LLM_API_KEY` | 开发期 DeepSeek | 经 LLM 网关调用 |

`.env` 查找顺序：`services/api/.env`（优先）→ `<当前工作目录>/.env`。

### 2.6 起服务验证

```powershell
# 后端
.\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000 --app-dir services\api
# 打开 http://127.0.0.1:8000/docs 看接口，或
powershell -File scripts\pg.ps1 -Command "select 1"   # 顺带验证 psql 编码

# 前端（另开窗口）
npm --prefix apps run dev      # → http://127.0.0.1:5173

# 依赖连通性一览
powershell -File scripts\services-status.ps1
```

登录：`worker01 / Kb@123456`（一线）｜`manager01 / Kb@123456`（管理）。

---

## 3. 生产部署（Windows 原生服务）

### 3.1 目录规划

```
D:\fault-kb            程序（git 仓库）
D:\kb-svc              第三方服务程序（minio / caddy / nssm / 推理服务）
D:\kb-data             数据（pg / minio / static / logs）—— 备份只备这个目录
```

### 3.2 MinIO（对象存储）

MinIO 官方 Windows 包**只有 `minio.exe`，不带 `mc.exe`**。本项目用自带的零依赖脚本建桶，无需 `mc`：

```powershell
# ① 启动（开发机实测目录 D:\MinIO；生产建议 D:\kb-svc\minio + 数据 D:\kb-data\minio）
$env:MINIO_ROOT_USER='admin'; $env:MINIO_ROOT_PASSWORD='admin123456'
D:\MinIO\bin\minio.exe server D:\MinIO\data --address "127.0.0.1:9000" --console-address "127.0.0.1:9001"

# ② 建 raw / thumb / export 三桶（幂等，标准库 SigV4，无需 mc / boto3）
.\.venv\Scripts\python.exe scripts\minio-buckets.py
#    凭据默认从 services\api\.env 的 KB_S3_* 读取，也可显式传参：
#    --endpoint http://127.0.0.1:9000 --access-key admin --secret-key admin123456

# ③ 冒烟：写入 → 读回 → 预签名 URL 直连下载 → 删除（I0-2 验收点）
.\.venv\Scripts\python.exe scripts\storage-smoke.py

# ④ 确认系统识别到对象存储（不是降级到 LOCAL）
.\.venv\Scripts\python.exe scripts\capabilities.py     # storage_mode 应为 MINIO
```

`.env` 对应配置：

```ini
KB_STORAGE_MODE=MINIO
KB_S3_ENDPOINT=http://127.0.0.1:9000
KB_S3_ACCESS_KEY=admin
KB_S3_SECRET_KEY=<密码>
KB_S3_REGION=us-east-1
```

> ⚠️ 开发期用的是 MinIO root 账号；生产应建独立账号并只授权三桶，root 仅用于运维。
> 控制台 `http://127.0.0.1:9001` 可肉眼确认桶与对象。

### 3.3 Caddy（HTTPS + 静态托管 + 反代）

Caddy 是**单文件程序**，离线环境从有网机器下载 `caddy_windows_amd64.zip` 拷过来即可：

```
下载：https://caddyserver.com/api/download?os=windows&arch=amd64
放置：D:\kb-svc\caddy\caddy.exe
配置：deploy\Caddyfile（仓库内，已按“单入口”写好）
```

`deploy\Caddyfile` 的核心是三点：`/api/*` 反代到 `127.0.0.1:8000`（`flush_interval -1` 不缓冲流式响应）、
其余路径托管 `apps\dist` 静态文件、`try_files {path} /index.html` 让前端路由刷新不 404。
带 hash 的 `/assets/*` 长缓存，`index.html` 不缓存。

```powershell
# 检查环境（找不到 caddy.exe 会打印下载指引并退出）
powershell -File scripts\caddy.ps1

# 校验配置 → 后台启动 → 自动校验 /api/v1/healthz
powershell -File scripts\caddy.ps1 -Action start

# 状态 / 停止
powershell -File scripts\caddy.ps1 -Action status
powershell -File scripts\caddy.ps1 -Action stop

# 验证：经反代与直连应完全一致
Invoke-WebRequest http://127.0.0.1:8080/api/v1/healthz -UseBasicParsing
Invoke-WebRequest http://127.0.0.1:8000/api/v1/healthz -UseBasicParsing
```

生产换 HTTPS 时只改 `deploy\Caddyfile` 末尾注释那段（域名 + `tls <证书> <私钥>` 或 `tls internal`），
其余 handle 块不动。

> **也可以完全不装 Caddy**：`KB_SERVE_STATIC=true` 时 API 进程会顺带托管 `apps/dist`，
> 8000 一个端口就同时是页面和接口（同源，无 CORS）。代价是没有 HTTPS/压缩/多站点，
> 内网单机足够用。两种方式二选一，别同时开：
>
> ```powershell
> npm --prefix apps run build                      # 先产出 apps\dist
> # .env: KB_SERVE_STATIC=true
> .\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000 --app-dir services\api
> # → http://127.0.0.1:8000/ 是前端，/api/v1/healthz 是接口，/diagnosis/xxx 深链不 404
> ```

### 3.4 注册为 Windows 服务 / 开机自启

PostgreSQL 安装包已自带服务 `postgresql-x64-16`（Automatic），只需 API / MinIO / Caddy 三个。
两种后端二选一，脚本一次搞定：

```powershell
# 先看计划（不修改系统，任何权限都能跑）
powershell -File scripts\services-install.ps1 -Action dryrun

# 方式 A（推荐）：NSSM —— 有崩溃重启 + 日志滚动
#   下载 https://nssm.cc/download 解压出 nssm.exe（单文件）放 D:\kb-svc\nssm\nssm.exe
powershell -File scripts\services-install.ps1 -Backend nssm -Action install -Start   # 需管理员

# 方式 B（零下载兜底）：计划任务 —— 开机以 SYSTEM 运行
powershell -File scripts\services-install.ps1 -Backend scheduled -Action install  # 需管理员

# 已注册过、只想刷新配置（幂等，不会报 "服务已存在"）
powershell -File scripts\services-install.ps1 -Action install
# 想彻底重建
powershell -File scripts\services-install.ps1 -Action install -Force

# 验证 / 卸载
powershell -File scripts\services-install.ps1 -Action status
powershell -File scripts\services-install.ps1 -Action uninstall
```

> 计划任务后端**不继承 shell 环境变量**，MinIO 的账号密码要写进系统环境变量：
> `[Environment]::SetEnvironmentVariable("MINIO_ROOT_USER","admin","Machine")`（密码同理）。
> NSSM 后端由脚本用 `AppEnvironmentExtra` 注入，无需系统环境变量。

脚本做的事（等价于手敲 NSSM 命令，出问题可对照）：

```powershell
D:\kb-svc\nssm\nssm.exe install kb-api  "D:\知识库\fault-kb\.venv\Scripts\python.exe" "-m uvicorn app.main:app --host 127.0.0.1 --port 8000 --app-dir D:\知识库\fault-kb\services\api"
D:\kb-svc\nssm\nssm.exe set kb-api AppDirectory "D:\知识库\fault-kb"
D:\kb-svc\nssm\nssm.exe set kb-api Start SERVICE_AUTO_START
D:\kb-svc\nssm\nssm.exe set kb-api DependOnService postgresql-x64-16
D:\kb-svc\nssm\nssm.exe set kb-api AppStdout D:\kb-data\logs\kb-api.out.log
# kb-minio / kb-caddy 同理；Caddy 依赖 kb-api（反代目标先起）
```

> **踩过的坑（前三个会让服务"注册成功但起不来"，第四个会让它"起来了但行为不对"）**
> 1. `AppStdout`/`AppStderr` 指向的**目录必须已存在**（`D:\kb-data\logs`），
>    否则 nssm 打不开重定向文件，进程秒退。脚本已自动建目录。
> 2. **MinIO 必须注入 `MINIO_ROOT_USER`/`MINIO_ROOT_PASSWORD`**，否则它会用默认
>    `minioadmin/minioadmin`，与应用 `.env` 的 `KB_S3_*` 不匹配 → `storage_mode` 静默降级为 `LOCAL`。
>    脚本从 `.env` 读取后注入。
> 3. PostgreSQL 是原生服务，**不能用 `nssm set`**（会报 `is not a valid NSSM service`），
>    改启动类型用 `Set-Service -StartupType Automatic`。
> 4. **`AppEnvironmentExtra` 是"粘住"的**：注入过的变量，之后不显式 `nssm reset` 就会一直生效，
>    而环境变量优先级**高于** `.env`。踩过的坑：早期脚本给 kb-api 注入过 `KB_APP_ENV=prod`，
>    服务于是一直跑在 prod 档位 —— 占位接口不挂载、前端页面接口全 404，还极难看出来
>    （日志只会提示"生产环境仍在使用默认 JWT 密钥"）。现在脚本对"无附加变量"的服务主动 `reset`。
>    自检：`nssm get kb-api AppEnvironmentExtra` 应为空，且 `GET /api/v1/healthz` 的 `env` 字段应为 `dev`。
>
> 另外 `Start-Service kb-caddy` 时出现的"正在等待服务启动…"警告属正常：
> nssm 外层进程要先起来再拉起 caddy，SCM 会等几秒才收到 RUNNING。

### 3.5 生产环境必做的四件事

1. `.env` 里 `KB_APP_ENV=prod`、`KB_JWT_SECRET` 换成随机长串、数据库密码换强密码；
2. Windows Defender 排除 `D:\kb-data`、`D:\知识库\fault-kb\.venv`（否则首轮向量化会慢数倍）；
3. 备份：`pg_dump -Fc` 日备 + MinIO `mc mirror`；**向量不备份**（由原文重建，GPU 下 10~20 分钟）；
4. **整机重启一次**，确认所有服务自动恢复（这是"装完即冻结"的前置验证）。

### 3.6 固化清单

```powershell
powershell -File scripts\gen-deployment-lock.ps1     # → deployment.lock
```

记录 OS / Python / npm / 依赖版本 / GPU 驱动 / git 提交，随交付归档。因为系统**装完即冻结**，
将来重建环境按这份清单逐项复原即可（不做在线升级）。

---

## 4. 验收清单

```powershell
cd D:\知识库\fault-kb

# 1) 门禁全绿
powershell -ExecutionPolicy Bypass -File scripts\check.ps1

# 2) 依赖连通性
powershell -File scripts\services-status.ps1

# 3) 数据库自检（扩展 / 1024 维向量 / HNSW）
powershell -File scripts\pg.ps1 -File db\init\099_verify.sql

# 4) 表结构（期望 30 张）
powershell -File scripts\pg.ps1 -Command "select count(*) from information_schema.tables where table_schema='public' and table_name<>'alembic_version';"

# 5) 契约对齐
.\.venv\Scripts\python.exe scripts\api_contract_diff.py --check

# 6) 登录可用
$body = @{ username='worker01'; password='Kb@123456' } | ConvertTo-Json
Invoke-RestMethod -Uri 'http://127.0.0.1:8000/api/v1/auth/login' -Method Post -Body $body -ContentType 'application/json; charset=utf-8'
```

| 检查项 | 通过标准 |
|---|---|
| 后端门禁 | ruff + pytest 全绿 |
| 前端构建 | `npm --prefix apps run build` 成功 |
| 数据库 | 30 张表；`vector/pg_trgm/ltree` 三扩展齐全；HNSW 索引存在 |
| 接口 | 登录 200；employee 调 `/admin/whoami` 返回 403 |
| 服务化 | 整机重启后所有服务自动恢复 |
| 前端 | 打开 5173 能登录，菜单可点，能力告警条显示降级原因 |

---

## 5. 常见安装错误

| 错误 | 原因 | 处理 |
|---|---|---|
| `python -m venv` 报 `ensurepip ... exit status 1` | ensurepip 在该环境受限 | 用 `virtualenv` 建 venv（见 2.2） |
| `no pq wrapper available` | psycopg 缺 binary 版 | `pip install "psycopg[binary]>=3.2"` |
| `password authentication failed for user "kb"` | `.env` 是占位密码 | `scripts\set-db-password.ps1 -Password xxx -ResetRole` |
| `could not load library ... vector.dll` | pgvector 与 PG 版本/位数不匹配 | 用与 PG 16 x64 配套的 `vector.dll`（放 `PG\lib`） |
| `CREATE EXTENSION vector` 权限拒绝 | pgvector 未标 `trusted` | 用 `postgres` 超级用户执行 `002_extensions.sql` |
| `2097152 kB exceeds maximum 2097151 kB` | `maintenance_work_mem` 上限是 2GB−1kB | 用 `1900MB`（已在 `003_tuning.sql` 修正） |
| `effective_io_concurrency` 值无效 | Windows 无 `posix_fadvise()` | 必须设为 `0`（已修正） |
| 中文乱码 | 客户端/控制台/服务器消息三层编码不一致 | 用 `scripts\pg.ps1`；服务器侧已设 `lc_messages='C'` |
| `.ps1` 报语法错 | PS 5.1 需要 UTF-8 with BOM | 保存为 UTF-8 with BOM |
| `pip install` 卡住 | 内网限制 PyPI | 配镜像或离线 wheelhouse（`pip download` → `--no-index`） |
