# 01 · 前后端技术栈

> 依据：《智能诊断故障知识库系统·最终实施方案 v2.0》
> 原则：**冻结环境下能一次装好、一次跑对**。宁可少一个组件，不要多一类故障。

---

## 1. 总览

```
┌──────────── 前端（apps/）────────────┐        ┌──────────── 后端（services/api/）────────────┐
│ Vue 3.5 + TypeScript 5.9             │  HTTP  │ Python 3.12 + FastAPI + Pydantic v2          │
│ Element Plus 2.11 + Pinia 3          │ ─────► │ SQLAlchemy 2.0 + Alembic（同步 psycopg3）    │
│ Vue Router 4 + axios 1.13            │ /api/v1│ 标准库：hashlib.scrypt + hmac(JWT)           │
│ Vite 7 + Vitest 4（含 jsdom）         │        │                                                  │
└──────────────────────────────────────┘        └───────────────────────┬──────────────────────────┘
                                                                         │
                                    ┌────────────────────────────────────┼─────────────────────────┐
                                    ▼                                    ▼                          ▼
                        PostgreSQL 16 + pgvector               本地 GPU 推理服务            统一模型 API
                        （业务 + 向量 + 全文，同库）            （embed/rerank/OCR，HTTP）    （文本/视觉，经网关）
```

---

## 2. 前端

| 维度 | 选型 | 版本 | 为什么 |
|---|---|---|---|
| 框架 | Vue 3（组合式 API） | 3.5.x | 与既有前端一致；单文件组件 + `<script setup>` 上手快 |
| 语言 | TypeScript | 5.9.x | 接口契约靠类型兜住（`src/api/types.ts` 是契约权威） |
| UI | Element Plus | 2.11.x | 企业后台表格/表单/弹窗齐全，适合诊断台与看板 |
| 状态 | Pinia | 3.x | `stores/auth.ts`、`stores/capabilities.ts` 两个 store 足够 |
| 路由 | Vue Router | 4.6.x | 菜单按角色过滤（`router/navigation.ts`） |
| HTTP | axios | 1.13.x | 拦截器统一注入 Bearer、统一错误文案、401 自动清 token |
| 构建 | Vite | 7.x | 开发热更新；`build` 内含 `vue-tsc --noEmit` 做类型检查 |
| 测试 | Vitest + @vue/test-utils + jsdom | 4.x | 与 Vite 同源配置，零额外配置成本 |

**前端工程约定**

- 无 lint 脚本（刻意）：类型检查由 `vue-tsc` 在 `npm run build` 里完成，避免多一套 ESLint 配置漂移。
- 开发期不写死后端地址：`baseURL` 默认 `/api/v1`，由 Vite proxy 转发到 `127.0.0.1:8000`。
- 生产同域部署：Caddy 把 `apps/dist` 挂到 `/`，`/api/*` 反代到后端，**无需配 `VITE_API_BASE_URL`**。

---

## 3. 后端

| 维度 | 选型 | 版本 | 为什么 |
|---|---|---|---|
| 语言 | Python | **3.12** | 生态最全；3.13 的第三方 wheel 覆盖仍不如 3.12 |
| Web | FastAPI | ≥0.115 | Pydantic 校验 + OpenAPI 自动产出（契约比对的基础） |
| 校验 | Pydantic v2 / pydantic-settings | ≥2.9 / ≥2.6 | 结构化输出校验（防幻觉第四道闸）+ 配置分环境 |
| ORM | SQLAlchemy 2.0（同步） | ≥2.0 | `Mapped` 类型注解；同步驱动足够（瓶颈不在 ORM） |
| 驱动 | psycopg 3（**binary**） | ≥3.2 | 自带 libpq，冻结环境不依赖系统 DLL |
| 迁移 | Alembic | ≥1.13 | 显式版本化；支持离线生成 SQL 便于评审 |
| 向量类型 | pgvector-python | ≥0.3 | `Vector(1024)` + HNSW 索引声明式建表 |
| 密码哈希 | **`hashlib.scrypt`（标准库）** | — | 内存硬算法；零依赖，避免 argon2 的 C 构建风险 |
| 令牌 | **`hmac` + `base64` 手写 HS256 JWT** | — | 逻辑可审；严格校验 `alg`/`iss`/`exp`，拒绝 `alg=none` |
| 测试 | pytest + pytest-asyncio + httpx2 | ≥8.3 | starlette 1.x 的 TestClient 需要 httpx2 |
| 代码质量 | ruff（lint + format 一体） | ≥0.7 | 一个工具替代 flake8/black/isort |

**后端工程约定**

- `app/core/config.py` 是唯一配置入口：环境变量 `KB_*` 或 `services/api/.env`，**不硬编码**。
- `app/db/` 引擎**延迟创建**：`import app.db.models` 不需要数据库可用。
- 所有响应错误统一 `{code, message, detail, trace_id}`（`app/core/errors.py`）。
- 所有请求带 `X-Request-ID`（`app/core/middleware.py`），与日志、审计对齐。

---

## 4. 数据与检索

| 能力 | 选型 | 说明 |
|---|---|---|
| 业务数据 | PostgreSQL 16 | 单库承载业务 + 向量 + 全文（方案 3.2 的核心判断） |
| 向量检索 | **pgvector 0.8.x** + HNSW（`m=16, ef_construction=64`, `WHERE is_active`） | 15 万 chunk 量级单查询 5~20ms |
| 全文检索 | **jieba 分词 → `to_tsvector('simple', …)`** | Windows 上 zhparser 需 MSVC 编译，长期负担大 |
| 模糊/错别字 | `pg_trgm`（`similarity` / `%` 相似） | 型号、编号、口语化描述兜底 |
| 分类树 | `ltree` | 故障/设备分类路径查询 |
| 嵌入模型 | bge-m3（1024 维） | 本地 GPU 服务；换模型只需离线批处理 |
| 重排模型 | bge-reranker-v2-m3 | 精排输出即门控判据（`rerank_max`） |
| OCR | PaddleOCR / RapidOCR（ONNX） | 铭牌、报警码、截图 |

---

## 5. 刻意**不**引入的组件

| 候选 | 不用的理由 |
|---|---|
| Docker / Docker Desktop | 部署目标是 Windows 原生服务；Desktop 在企业超阈值时需付费订阅 |
| Redis / Memurai / Garnet | 任务队列用 PostgreSQL `SKIP LOCKED`，计数与锁用 PG；MVP 无需额外中间件 |
| OpenSearch | 5000 文档量级 PG 足够；且**三方案需要每路召回的原始分数**，PG 能拿到，OpenSearch 混合分跨来源不可比。保留 `outbox_event` 表作为升级路径 |
| Celery | Windows 不支持 prefork；`job` 表 + 多 worker 进程更可控、并发更好 |
| LangChain 检索抽象 | 其 `Retriever`/`VectorStore` 会丢逐条分数，而分数是门控与证据快照的命根子 |
| 微服务 / K8s | 70 用户、20 并发；模块化单体 + 单机部署足够 |

---

## 6. 依赖清单（用于离线/镜像环境准备）

**Python（`services/api/pyproject.toml`）**

```
运行时：fastapi uvicorn[standard] pydantic pydantic-settings
        sqlalchemy psycopg[binary] pgvector
开发：  pytest pytest-asyncio httpx2 ruff alembic
```

**前端（`apps/package.json`）**

```
运行时：vue vue-router pinia element-plus @element-plus/icons-vue axios
开发：  typescript vite @vitejs/plugin-vue vue-tsc vitest jsdom
        @vue/test-utils @types/node
```

**系统软件**

```
必装：Git、Python 3.12、Node.js 20/22/24、PostgreSQL 16（含 pgvector 扩展）
可选：MinIO（对象存储）、Caddy（反向代理）、NSSM（服务注册）
不需要：Docker、Redis、OpenSearch、GPU 驱动之外的任何中间件
```

> GPU（RTX 5070 Ti / 8000 / 4070S）只在**跑本地推理服务**时需要；MVP 阶段不启动推理服务时，
> `/capabilities` 会把 `search_mode` 降级为 `KEYWORD_ONLY`，系统仍可用。
