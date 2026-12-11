# 02 · 前后端设计方案（含图）

> 依据：《智能诊断故障知识库系统·最终实施方案 v2.0》
> 本文只描述**已定稿的架构**与**当前实现进度**；未实现部分明确标注迭代号。

---

## 1. 分层架构

```mermaid
flowchart TB
    subgraph FE["前端 apps/（Vue3 + Element Plus）"]
        V1["诊断台 DiagnosisView"]
        V2["案例库 / 知识库 / 导入 / 岗位标准 / 点检"]
        V3["反馈审核 / 运营看板（manager）"]
        S1["stores: auth / capabilities"]
    end

    subgraph GW["接入层"]
        CD["Caddy（HTTPS · 静态托管 · API 反代）"]
    end

    subgraph BE["后端 services/api（FastAPI 模块化单体）"]
        direction TB
        R1["routers: auth · capabilities · health · scaffold"]
        R2["（待实现）cases · knowledge · imports · diagnosis · feedback · analytics · inspection"]
        C1["core: config · errors · middleware(trace_id) · security"]
        D1["db: base · models(30 表) · seed · migrations"]
        A1["capabilities/probe：能力探测与降级矩阵"]
    end

    subgraph DATA["数据层"]
        PG[("PostgreSQL 16<br/>pgvector · pg_trgm · ltree")]
        FS[("LOCAL 文件 / MinIO")]
    end

    subgraph AI["推理与模型（外部依赖）"]
        GPU["本地 GPU 服务<br/>embed · rerank · OCR · VLM"]
        API["统一模型 API<br/>（开发期 DeepSeek）"]
    end

    FE -->|"/api/v1/*"| CD --> R1 & R2
    R1 & R2 --> C1
    R2 --> D1 --> PG
    R1 --> A1
    A1 -.探测.-> GPU
    R2 -.经 LLM 网关.-> API
    D1 -.文件.-> FS
```

**三条架构纪律**

1. **层间唯一出口**：业务代码访问模型只经 `llm/gateway`，访问检索只经检索层——否则能力降级、限流、用量审计无法集中生效。
2. **模块化单体**：不做微服务；按业务域分模块（kb / diagnose / feedback / analytics），共享一个事务边界。
3. **前端不可改动**：接口差异一律改后端；契约以 `apps/src/api/types.ts` 为准。

---

## 2. 目录职责

```
fault-kb/
├─ apps/                        # 前端工作台（不可改动）
│  └─ src/
│     ├─ api/{client,index,types}.ts   # ★ 契约权威：baseURL / 端点 / 类型
│     ├─ views/                        # 9 个页面
│     ├─ components/                   # CaseSteps / SourceDialog / CapabilityAlert …
│     ├─ stores/{auth,capabilities}.ts
│     └─ router/navigation.ts          # 菜单 × 角色
├─ services/api/
│  ├─ app/
│  │  ├─ main.py                # 装配：中间件 → 错误处理 → 路由
│  │  ├─ core/                  # config / errors / middleware / security
│  │  ├─ api/
│  │  │  ├─ deps.py             # get_db / get_current_user / require_role
│  │  │  └─ routes/             # auth · capabilities · health · scaffold
│  │  ├─ capabilities/probe.py  # 能力探测（TCP 探测 + TTL 缓存）
│  │  └─ db/
│  │     ├─ base.py             # Base + 命名约定 + Mixin
│  │     ├─ __init__.py         # 延迟引擎 + session_scope
│  │     ├─ models/             # 30 张表按域分文件
│  │     └─ seed.py             # 幂等种子
│  ├─ migrations/               # Alembic（0001_initial_schema）
│  └─ tests/                    # 7 个测试文件
├─ db/init/                     # 建库 / 扩展 / 调优 / 自检 SQL
├─ scripts/                     # 门禁 / 数据库 / 种子 / 契约比对 / 固化清单
└─ docs/                        # 本手册
```

---

## 3. 一次诊断的时序（含当前进度）

```mermaid
sequenceDiagram
    autonumber
    participant U as 工人（前端）
    participant A as FastAPI
    participant Q as job 表（PG 队列）
    participant R as 检索层（PG）
    participant G as LLM 网关
    participant DB as PostgreSQL

    U->>A: POST /diagnosis/sessions（文字+截图+设备/工序）
    A->>DB: 建会话 status=CREATED
    A-->>U: 200 会话对象（≤5s）
    U->>A: POST /diagnosis/sessions/{id}/analyze
    A->>Q: 入队（queue_mode=SYNC 时直接执行）
    A-->>U: 200 status=QUEUED
    loop 前端 1800ms 轮询
        U->>A: GET /diagnosis/sessions/{id}
        A-->>U: status=ANALYZING / COMPLETED
    end

    Note over Q,DB: —— 以下为 Worker 内部（I4 实现）——
    Q->>R: 多路召回（向量 top50 + 全文 top50 + 过滤）
    R-->>Q: 候选片段 + 各路原始分数
    Q->>R: 精排 top100 → rerank_max（门控判据）
    alt rerank_max < τ_low
        Q->>DB: 记 refusal（不生成）
    else 正常
        Q->>G: 分组证据 → 一次调用生成三条完整方案
        G-->>Q: 三候选（含引用）
        Q->>DB: diagnosis_candidate + diagnosis_evidence（冻结快照）
    end
    DB-->>U: 三方案 + answer_type + safety_notice
```

> **当前状态**：①~③ 之外的 `POST /diagnosis/*` 尚未实现（I4）。已实现的是登录、能力探测、只读列表占位。

---

## 4. 三方案生成与二元反馈（核心业务模型）

```mermaid
flowchart TD
    Q["工人描述故障（可带截图）"] --> P{"证据足够?"}
    P -->|"rerank_max < τ_low"| REF["EVIDENCE_ONLY<br/>不给方案 + 补充建议 + 转人工"]
    P -->|"τ_low ≤ s < τ_high"| WEAK["三方案但全部 LOW<br/>首条加‘请现场核实’"]
    P -->|"s ≥ τ_high"| STRONG["正常生成"]

    WEAK --> C1["候选1 首选<br/>rank1 案例整条"]
    STRONG --> C1
    C1 --> C2["候选2 异根因<br/>fault_type 不同的最高分案例"]
    C2 --> C3["候选3 兜底排查<br/>通用检查顺序"]

    C1 & C2 & C3 --> V{"逐条校验<br/>引用 / 接地 / schema"}
    V -->|"单条失败"| DROP["只摘该条 is_grounded=false"]
    V -->|"三条全废"| REF

    DROP & V --> FB["工人反馈（一次）"]
    FB -->|"合理，正确方案 1/2/3"| OK["verdict=SOLVED_WITH_n<br/>selected_candidate=n"]
    FB -->|"不合理，问题描述"| NG["verdict=NOT_SOLVED<br/>+ problem_detail"]
    NG --> ADM["管理员队列 SESSION_ASSIST<br/>辅助处理 + 更新知识"]
    OK --> EV["写 fault_event（统计口径）"]
```

**三条硬规则**

1. **不许凑数**：找不到"不同根因"的证据就只输出 2 条并说明。
2. **不做多轮循环**：一次给三个方案、一次反馈；反复往返会引发抵触、降低使用率。
3. **反馈二元化**：只有"合理（选 1/2/3）"和"不合理（描述问题）"，不给模糊中间态。

---

## 5. 能力降级矩阵

| 探测项 | 缺失时 | 系统行为 |
|---|---|---|
| `embedding`（向量服务） | 无法向量召回 | `search_mode=KEYWORD_ONLY`，仅 jieba 全文召回 |
| `llm`（生成模型） | 无法生成方案 | `answer_type=EVIDENCE_ONLY`，只给证据与相似案例 |
| `vlm`（图像理解） | 只看 OCR 文本 | 降级为"OCR + 工人文字描述"，前端提示 |
| `storage`（MinIO） | 对象存储不可用 | `storage_mode=LOCAL`，本地目录 |
| `queue`（异步队列） | 无队列 | `queue_mode=SYNC`，请求内同步执行 |
| `internet`（受控联网） | 无外网 | 仅内部知识；`messages` 说明 |

所有降级都必须：① 写 `capability_message`；② 出现在 `/capabilities` 的 `messages[]`；③ 计入降级统计。
**静默降级比降级本身更危险。**

---

## 6. 数据模型（核心 14 张表的关系）

```mermaid
erDiagram
    sys_user ||--o{ diagnosis_session : "发起"
    sys_user ||--o{ feedback : "提交"
    diagnosis_session ||--o{ diagnosis_message : "对话"
    diagnosis_session ||--o{ diagnosis_candidate : "三候选"
    diagnosis_session ||--o{ diagnosis_evidence : "证据快照"
    diagnosis_session ||--o{ feedback : "反馈"
    diagnosis_candidate ||--o{ diagnosis_evidence : "引用"

    document ||--o{ document_section : "章节"
    document ||--o{ document_chunk : "切片(向量+全文)"
    document ||--o{ fault_case : "来源"
    fault_case ||--o{ case_step : "步骤"
    fault_case ||--o{ case_version : "不可变版本"

    feedback ||--o| review_task : "未解决→管理员"
    review_task ||--o{ knowledge_task : "知识更新"
    feedback ||--o| fault_event : "事件事实"

    fault_case {
        bigint id PK
        varchar case_no UK
        varchar fault_type
        varchar status "DRAFT/PENDING_REVIEW/PUBLISHED/REJECTED/ARCHIVED"
        int version
        bool verified
    }
    diagnosis_candidate {
        bigint id PK
        smallint rank_no "1..3 CHECK"
        varchar strategy "TOP_CASE/ALT_CAUSE/FALLBACK"
        varchar confidence "HIGH/MEDIUM/LOW"
        jsonb steps
        jsonb citations
        bool is_grounded
    }
    diagnosis_evidence {
        bigint id PK
        text snapshot "冻结原文，非指针"
        jsonb scores "vec/bm25/rrf/rerank"
    }
    feedback {
        bigint id PK
        varchar verdict "SOLVED_WITH_1/2/3 | NOT_SOLVED"
        smallint selected_candidate
        varchar status "RESOLVED/PARTIAL/UNRESOLVED"
        text problem_detail
    }
    document_chunk {
        bigint id PK
        text content
        varchar source_locator
        vector embedding "1024 维 + HNSW"
        tsvector tsv "jieba + GIN"
        bool is_active
    }
```

完整 30 张表见 `services/api/app/db/models/`。

---

## 7. 部署拓扑（单机 Windows）

```mermaid
flowchart LR
    subgraph Client["内网客户端"]
        B["浏览器（工人 / 管理员）"]
    end
    subgraph Server["Windows 10 Pro 单机"]
        CD["Caddy :443/8080<br/>静态 + 反代"]
        API["uvicorn :8000<br/>FastAPI"]
        WK["worker 进程<br/>（job 表轮询）"]
        PG[("PostgreSQL :5432<br/>kb 库")]
        MIN["MinIO :9000（可选）"]
        INF["推理服务 :8001-8003（可选）"]
    end
    B -->|HTTPS| CD
    CD -->|/api/*| API
    API --> PG
    WK --> PG
    API -.可选.-> MIN
    API -.经网关.-> API2["统一模型 API"]
    API -.可选.-> INF
```

- 程序放 `D:\fault-kb` / `D:\kb-svc`，数据放 `D:\kb-data`（备份只备数据目录）。
- 服务用 NSSM 注册，开机自启；**装完即冻结**，版本由 `deployment.lock` 固化。

---

## 8. 当前实现进度

| 迭代 | 内容 | 状态 |
|---|---|---|
| I0-1 | PostgreSQL 16 + pgvector + 调优 | ✅ |
| I0-4/0-5 | 统一错误体 + trace_id + `/capabilities` 降级矩阵 | ✅ |
| I0-6 | OpenAPI ↔ 前端 TS 契约比对 | ✅ |
| I1-1 | 30 张表模型 + Alembic 迁移 | ✅ |
| I1-2 | 种子数据（账号/阈值/字典/预警规则） | ✅ |
| I1-3/1-4 | 登录鉴权（scrypt + HS256 JWT）+ RBAC | ✅ |
| I1-5 | 审计封装（双事务语义）+ append-only 触发器 | ✅ |
| — | 只读列表占位（仅非生产） | ✅ 临时 |
| I0-2 | MinIO 三桶 + 存储抽象（LOCAL/MINIO，零依赖 SigV4） | ✅ |
| I0-3 | Caddy 反代 + 静态托管（8080 → 8000 + apps/dist） | ✅ |
| I0-7 | NSSM 服务注册（kb-api / kb-minio / kb-caddy） | ✅ 待重启验证 |
| I2 | Word 导入 → 切片 → 检索 | ⬜ **下一步** |
| I3~I7 | 案例 / 诊断三方案 / 闭环 / 统计 / 点检 | ⬜ |
