# fault-kb · 智能诊断故障知识库系统

> 方案基线：《智能诊断故障知识库系统·最终实施方案 v2.0》+《实施计划表 v2.0》（位于 `D:\知识库`）
> 本仓库按方案第 9 章 **API 契约**实现（契约权威 = `apps/src/api/types.ts`），按 **I0~I8 迭代**推进
> 当前阶段：**I1 完成**，下一步 I2（Word 导入 → 切片 → 检索）

---

## 快速开始（5 分钟）

```powershell
cd D:\知识库\fault-kb

# ① 起后端（热重载）
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000 --app-dir services\api

# ② 起前端（另开窗口）
npm --prefix apps run dev          # → http://127.0.0.1:5173

# ③ 登录：worker01 / Kb@123456（一线）或 manager01 / Kb@123456（管理）
```

**首次安装**（装软件 → 建库 → 建表 → 灌种子）见 [docs/05-install-deploy.md](docs/05-install-deploy.md)。

---

## 目录结构

```
fault-kb/
├─ apps/                        # ★ 前端工作台（Vue3 + Element Plus，不可改动）
│  └─ src/api/{client,index,types}.ts   # ★ 契约权威
├─ services/api/                # ★ 后端（FastAPI，Python 3.12）
│  ├─ app/{api,core,db,capabilities}/
│  └─ migrations/               # Alembic（30 张表）
├─ db/init/                     # 建库 / 扩展 / 调优 / 自检 SQL
├─ scripts/                     # 门禁 / 数据库 / 种子 / 契约比对 / 固化清单
└─ docs/                        # ★ 项目手册（见下方导航）
```

---

## 文档导航

| 我想… | 看这里 |
|---|---|
| 了解用了什么技术、为什么 | [docs/01-tech-stack.md](docs/01-tech-stack.md) |
| 看架构图 / 三方案流程 / ER 图 | [docs/02-architecture.md](docs/02-architecture.md) |
| 查接口约定 / 某个接口实现没 | [docs/03-api-contract.md](docs/03-api-contract.md) |
| 日常开发怎么跑、怎么排错 | [docs/04-usage.md](docs/04-usage.md) |
| 从零安装 / 生产部署 | [docs/05-install-deploy.md](docs/05-install-deploy.md) |
| 全部文档索引与当前进度 | [docs/README.md](docs/README.md) |

---

## 常用命令

| 命令 | 作用 |
|---|---|
| `powershell -File scripts\check.ps1` | 门禁：后端 ruff+pytest，前端 build+test |
| `powershell -File scripts\services-status.ps1` | 依赖连通性（PG / API / 可选件 / 表结构） |
| `powershell -File scripts\pg.ps1 -File db\init\099_verify.sql` | 跑 SQL（自带编码修复，不乱码） |
| `powershell -File scripts\seed.ps1` | 灌种子数据（幂等） |
| `powershell -File scripts\set-db-password.ps1 -Password xxx -ResetRole` | 重设库密码并写 `.env` |
| `.\.venv\Scripts\python.exe scripts\api_contract_diff.py` | 生成契约差异报告 |
| `powershell -File scripts\gen-deployment-lock.ps1` | 生成 `deployment.lock` 环境固化清单 |
| `powershell -File scripts\commit.ps1 "feat(I2-1): ..." -All` | 安全提交（防中文被吞） |

---

## 三条铁律

1. **前端不可改动**：任何接口差异一律改后端；契约以 `apps/src/api/types.ts` 为准。
2. **脚本必须 UTF-8 with BOM**：PowerShell 5.1 无 BOM 会按 ANSI 解析中文，报"字符串缺少终止符"之类诡异错误。
3. **装完即冻结**：不做在线升级；版本由 `deployment.lock` 固化，迁移只增不改。

---

## 已知环境问题（本机实测踩过的坑）

| 现象 | 原因 | 处理 |
|---|---|---|
| `python -m venv` 报 `ensurepip ... exit status 1` | 该环境 ensurepip 受限 | `python -m virtualenv .venv --python 3.12` |
| `no pq wrapper available` / `libpq library not found` | psycopg 缺 binary 版 | `pip install --upgrade "psycopg[binary]>=3.2"` |
| `password authentication failed for user "kb"` | `.env` 是占位密码 | `scripts\set-db-password.ps1 -Password xxx -ResetRole` |
| psql 中文乱码 | 客户端/控制台/服务器消息三层编码不一致 | 用 `scripts\pg.ps1`；服务器已设 `lc_messages='C'` |
| `.ps1` 改完报语法错或中文乱码 | PS 5.1 需要 UTF-8 with BOM | 存为 UTF-8 with BOM |
| `'D:\...\psql.exe' -U postgres` 报"意外的标记 -U" | 少了调用运算符 `&` | `& 'D:\...\psql.exe' -U postgres` |
| `git commit` 出现空信息提交 | 终端吞掉了 `-m` 的中文/引号 | 用 `scripts\commit.ps1` |
| `LF will be replaced by CRLF` 警告 | 行尾不一致 | 已统一 LF；必要时 `git add --renormalize .` |
| 前端页面全 404 | 后端端口不是 8000，或 `KB_APP_ENV=prod` 未挂占位接口 | 检查端口与 `.env` |

更多排错见 [docs/04-usage.md](docs/04-usage.md) 第 8 节。
