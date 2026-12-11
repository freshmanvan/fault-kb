# 04 · 使用方法（开发者日常）

> 面向"每天要动这个仓库的人"。安装部署见 [05-install-deploy.md](05-install-deploy.md)。

---

## 1. 每天的三条命令

```powershell
cd D:\知识库\fault-kb

# ① 起后端（热重载）
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000 --app-dir services\api

# ② 起前端（另开窗口）
npm --prefix apps run dev          # → http://127.0.0.1:5173

# ③ 提交前跑门禁
powershell -ExecutionPolicy Bypass -File scripts\check.ps1
```

**演示账号**：`worker01 / Kb@123456`（一线）、`manager01 / Kb@123456`（管理）。

> 后端端口必须是 **8000**：`apps/vite.config.ts` 的代理写死 `http://127.0.0.1:8000`。

---

## 2. 脚本清单（scripts/）

| 脚本 | 用途 | 常用参数 |
|---|---|---|
| `check.ps1` | 一键门禁：后端 ruff + pytest，前端 build + test | `-SkipApi` / `-SkipWeb` |
| `pg.ps1` | 带正确编码跑 psql（**解决中文乱码**） | `-File db\init\099_verify.sql` 或 `-Command "select 1"` |
| `db-init.ps1` | 建角色/建库/装扩展/自检（幂等） | `-Tuning` 顺带调参 |
| `set-db-password.ps1` | 设/重置数据库密码并写 `.env` | `-Password xxx -ResetRole` |
| `seed.ps1` | 灌种子数据（账号/阈值/字典/预警规则） | `-Password xxx -ResetPassword` |
| `api_contract_diff.py` | OpenAPI ↔ 前端 TS 契约比对 | `--check` 有阻断差异则退出 1 |
| `minio-buckets.py` | 建 `raw/thumb/export` 三桶（零依赖 SigV4，无需 mc） | `--list` 只看不建 |
| `storage-smoke.py` | 存储冒烟：写→读回→预签名直连下载→删除 | `--mode LOCAL` 可切成本地存储 |
| `capabilities.py` | 打印当前能力矩阵（看 `storage_mode` 是否降级） | — |
| `caddy.ps1` | Caddy 检查/校验/启停（反代 8080 → API 8000） | `-Action check\|validate\|start\|stop\|status` |
| `services-install.ps1` | 注册开机自启（NSSM 或计划任务） | `-Action dryrun\|install\|status\|uninstall` |
| `make-sample-docs.py` | 生成样例故障文档（5 篇 docx，含表格与图片说明） | `-OutDir D:\kb-test-docs --force` |
| `services-status.ps1` | 依赖连通性检查（PG / API / 可选件） | — |
| `gen-deployment-lock.ps1` | 生成 `deployment.lock` 环境固化清单 | `-OutFile xxx` |
| `commit.ps1` | 安全提交（避免终端吞掉中文/引号） | `"feat(I2-1): ..." -All -Push` |
| `install-hooks.ps1` | 启用 commit-msg 钩子（可选） | — |

---

## 3. 数据库操作

```powershell
# 建表 / 升级到最新
cd services\api
..\..\.venv\Scripts\python.exe -m alembic upgrade head

# 当前版本 / 回滚一版
..\..\.venv\Scripts\python.exe -m alembic current
..\..\.venv\Scripts\python.exe -m alembic downgrade -1

# 改完模型后生成增量迁移（必须 review 后再 upgrade）
..\..\.venv\Scripts\python.exe -m alembic revision --autogenerate -m "add xxx"

# 直接查库（避免中文乱码）
cd ..\..
powershell -File scripts\pg.ps1 -Command "select count(*) from information_schema.tables where table_schema='public';"
```

> ⚠️ **迁移纪律**：`0001_initial_schema` 用 `Base.metadata.create_all()`（表结构只写在模型里）。
> 之后任何结构变更**必须是显式增量迁移**，不能再往 0001 追加。

---

## 4. 测试

```powershell
cd services\api

# 默认：纯单元测试（不需要数据库）
..\..\.venv\Scripts\python.exe -m pytest -q

# 含数据库的集成测试（认证 / RBAC / 占位接口）
$env:KB_TEST_WITH_DB='1'
..\..\.venv\Scripts\python.exe -m pytest -q
Remove-Item Env:\KB_TEST_WITH_DB
```

| 测试文件 | 覆盖 | 需要 DB |
|---|---|---|
| `test_security.py` | 口令哈希/盐、JWT 往返、过期、篡改、错密钥、`alg=none` | ❌ |
| `test_models.py` | 30 表齐全、bigserial 主键、三候选约束、向量维度、HNSW/GIN 索引 | ❌ |
| `test_capabilities.py` | 契约字段、降级到 KEYWORD_ONLY、无密钥提示 | ❌ |
| `test_errors.py` | 统一错误体、trace_id 生成/复用、422 结构 | ❌ |
| `test_scaffold.py` | 占位接口形状、生产档位不挂载 | 部分 |
| `test_auth_api.py` | 登录/错密码/未知用户/me/RBAC 403+200/失败计数锁定 | ✅ |
| `test_storage.py` | 本地存储往返、路径穿越拦截、预签名签名与过期 | ❌ |
| `test_static_site.py` | `/api` 优先、SPA 深链回退 index.html | ❌ |
| `test_audit.py` | 动作名扫描（埋点不失效的保证）、快照瘦身、上下文采集、append-only 触发器 | 部分 |

---

## 5. 加一个接口的标准动作

1. **读前端契约**：确认 `apps/src/api/index.ts` 里的调用方式与 `types.ts` 的返回类型。
2. **写路由**：`app/api/routes/xxx.py`，用 `CurrentUser` / `ManagerUser` / `require_role("manager")` 做鉴权，`DbSession` 注入会话。
3. **写 Pydantic 模型**：字段名、类型、可空性严格对齐 TS。
4. **补审计埋点**（写操作必须有）：先在 `app/core/audit.py::AUDIT_ACTIONS` 登记动作名，再调 `audit()`；失败路径用 `audit_isolated()`。清单见 `docs/06-audit-checklist.md`。
5. **补测试**：放在 `tests/test_xxx.py`，需要库的用 `KB_TEST_WITH_DB` 网关。
6. **跑契约比对**：`python scripts\api_contract_diff.py`，确认 0 阻断差异。
7. **更新文档**：在 `docs/03-api-contract.md` 的状态列打勾。

> 若该接口还在 `scaffold.py` 里占位，实现后**删除对应占位路由**，否则会出现两份实现。
> 鉴权别手写 `if role != ...`：那样越权不会留审计；统一用 `require_role()` / `ManagerUser`。

---

## 6. 改数据库的标准动作

1. 改 `app/db/models/*.py`（字段/索引/约束）。
2. `alembic revision --autogenerate -m "..."` → **人工 review 生成的迁移**（重点看：是否误删列、是否漏索引、默认值是否合理）。
3. `alembic upgrade head`。
4. 补/改 `tests/test_models.py` 的断言（表数、关键约束）。
5. 提交时 README/文档里的"30 张表"若变化要同步。

---

## 7. 提交规范

```powershell
# 推荐用脚本（Windows 终端有时会吞掉中文/引号，导致空信息提交）
powershell -File scripts\commit.ps1 "feat(I2-1): Word 解析器" -All
powershell -File scripts\commit.ps1 "fix(api): 修正 /cases 分页" -All -Push
```

格式：`<type>(<scope>): <subject>`，`type ∈ feat|fix|refactor|test|docs|chore|perf|style|build|ci`；
`scope` 用迭代号或模块（`I2-1`、`api`、`db`、`web`）。

---

## 8. 排错速查

| 现象 | 原因 | 处理 |
|---|---|---|
| `password authentication failed for user "kb"` | `.env` 里是占位密码 | `scripts\set-db-password.ps1 -Password xxx -ResetRole` |
| `no pq wrapper available` | psycopg 没装 binary 版 | `pip install --upgrade "psycopg[binary]>=3.2"` |
| psql 中文乱码 | 三层编码不一致（客户端/控制台/服务器消息） | 用 `scripts\pg.ps1` 跑，或设 `PGCLIENTENCODING=UTF8` |
| `python -m venv` 报 `ensurepip` 失败 | 某些环境 ensurepip 受限 | 用 `python -m virtualenv .venv --python 3.12` |
| 改了 `.env` 不生效 | 旧版本按 CWD 找 `.env`（已修） | 现在优先读 `services\api\.env`；确认无同名环境变量覆盖 |
| `.ps1` 改完报语法错/中文乱码 | PS 5.1 需要 UTF-8 with BOM | 保存为 UTF-8 with BOM |
| `'D:\...\psql.exe' -U postgres` 报"意外的标记 -U" | 漏了调用运算符 `&` | `& 'D:\...\psql.exe' -U postgres` |
| 前端页面全 404 | 后端端口不是 8000，或 `KB_APP_ENV=prod` 没挂占位 | 检查端口与 `.env` |
| `git commit` 报空信息 | 终端吞了 `-m` 内容 | 用 `scripts\commit.ps1` |
| `LF will be replaced by CRLF` 警告 | 文件是 LF、`.gitattributes` 要求不一致 | 已统一为 LF；若再出现跑 `git add --renormalize .` |

---

## 9. 代码定位速查

| 我要改… | 去这里 |
|---|---|
| 配置项 / 阈值 / 开关 | `services/api/app/core/config.py` + `services/api/.env` |
| 错误响应格式 | `services/api/app/core/errors.py` |
| 鉴权 / 角色校验 | `services/api/app/api/deps.py`、`app/core/security.py` |
| 数据表结构 | `services/api/app/db/models/*.py` |
| 能力探测/降级 | `services/api/app/capabilities/probe.py` |
| 种子数据 | `services/api/app/db/seed.py` |
| 前端接口调用 | `apps/src/api/index.ts`（契约）、`client.ts`（拦截器） |
| 前端菜单与权限 | `apps/src/router/navigation.ts` |
| 接口契约报告 | `docs/api-contract-diff.md`（自动生成） |
