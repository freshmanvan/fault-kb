# 03 · 前后端 API 约定

> **契约权威是代码**：`apps/src/api/types.ts`（类型）与 `apps/src/api/index.ts`（端点）。
> 本文是它的可读摘要；**任何差异一律改后端**，不改前端。
> 逐字段比对用 `scripts/api_contract_diff.py` 自动生成 `docs/api-contract-diff.md`。

---

## 1. 通用约定

| 项 | 约定 |
|---|---|
| 前缀 | `/api/v1`（前端 `baseURL` 默认值，可用 `VITE_API_BASE_URL` 覆盖） |
| 认证 | `Authorization: Bearer <access_token>`；前端存 `localStorage['fdd_access_token']` |
| 内容类型 | 请求/响应 UTF-8 JSON；文件上传 `multipart/form-data` |
| 时间 | ISO 8601 带时区（`2026-12-10T16:00:00+08:00`） |
| 主键 | PostgreSQL `bigserial` → JSON 数字；前端类型为 `number \| string` 都接受 |
| 请求追踪 | 服务端读/生成 `X-Request-ID`，回写同名响应头；错误体里是 `trace_id` |
| 超时 | 前端 axios 30s —— 因此**长任务必须异步 + 轮询**，接口不能挂住 |
| 幂等 | 写接口支持 `Idempotency-Key`（防重复会话/重复反馈，后续实现） |
| 列表 | 统一返回**数组**或 `{items: [...]}`；前端 `asArray()` 两者都兼容 |
| 分页 | MVP 数据量小可全量返回；超过 200 条再引入 `?page&size` 或 `?cursor` |

### 1.1 错误响应（统一体）

```json
{
  "code": 401,
  "message": "用户名或密码错误",
  "detail": "用户名或密码错误",
  "trace_id": "80d5cdf1f1a942c0"
}
```

- `detail` 在参数校验失败时是**结构化数组**：`[{"loc":"query.refresh","msg":"...","type":"..."}]`
- 前端 `client.ts` 取文案顺序：`detail`（字符串/数组）→ `error.message` → `message`，三层都能用
- 401 → 前端清 token 并跳登录；403 → 提示"无权执行该操作"

### 1.2 状态枚举（前后端必须一致）

| 域 | 取值 |
|---|---|
| 会话/消息/导入任务 | 进行中：`CREATED|QUEUED|RUNNING|PROCESSING|ANALYZING`；终态：`COMPLETED|FAILED` |
| 案例 | `DRAFT | PENDING_REVIEW | PUBLISHED | REJECTED | ARCHIVED` |
| 反馈 | `status`: `RESOLVED|PARTIAL|UNRESOLVED`；`verdict`: `SOLVED_WITH_1|SOLVED_WITH_2|SOLVED_WITH_3|NOT_SOLVED` |
| 候选策略 | `TOP_CASE | ALT_CAUSE | FALLBACK` |
| 置信度 | `HIGH | MEDIUM | LOW` |
| 风险等级 | `S1 | S2 | S3` |
| 知识库类型 | `TEST_CASE | PRODUCT | QUALITY` |
| 角色 | `employee | manager` |
| 检索模式 | `HYBRID | VECTOR | KEYWORD_ONLY` |

---

## 2. 端点总表（35 个，前端已全部调用）

图例：✅ 已实现 ｜ ⚠️ 占位（返回空数据，仅非生产挂载） ｜ ⬜ 待实现（标注迭代）

| # | 方法 | 路径 | 返回类型 | 状态 |
|---|---|---|---|---|
| 1 | POST | `/auth/login` | `LoginResponse` | ✅ I1-3 |
| 2 | GET | `/auth/me` | `User` | ✅ I1-3 |
| 3 | GET | `/capabilities` | `Capabilities` | ✅ I0-5 |
| 4 | POST | `/files` | `FileRecord` | ⬜ I2-5 |
| 5 | POST | `/imports/word` | `ImportTask` | ⬜ I2-5 |
| 6 | GET | `/imports/{id}` | `ImportTask` | ⬜ I2-5 |
| 7 | GET | `/cases` | `FaultCase[]` | ⚠️ I3-1 |
| 8 | POST | `/cases` | `FaultCase` | ⬜ I3-1 |
| 9 | GET | `/cases/{id}` | `FaultCase` | ⬜ I3-1 |
| 10 | PUT | `/cases/{id}` | `FaultCase` | ⬜ I3-2 |
| 11 | POST | `/cases/{id}/reviews` | — | ⬜ I3-3 |
| 12 | POST | `/cases/{id}/publish` | — | ⬜ I3-3 |
| 13 | POST | `/cases/{id}/archive` | — | ⬜ I3-3 |
| 14 | GET | `/documents/{id}` | `DocumentDetail` | ⬜ I2-7 |
| 15 | POST | `/diagnosis/sessions` | `DiagnosisSession` | ⬜ I4-1 |
| 16 | POST | `/diagnosis/sessions/{id}/analyze` | `DiagnosisSession` | ⬜ I4-2 |
| 17 | GET | `/diagnosis/sessions/{id}` | `DiagnosisSession` | ⬜ I4-2 |
| 18 | POST | `/diagnosis/sessions/{id}/messages` | `DiagnosisSession` | ⬜ I4-2 |
| 19 | POST | `/diagnosis/sessions/{id}/feedback` | — | ⬜ I5-1 |
| 20 | GET | `/review-tasks` | `ReviewTask[]` | ⚠️ I5-3 |
| 21 | POST | `/review-tasks/{id}/decision` | — | ⬜ I5-3 |
| 22 | GET | `/analytics/faults` | `FaultAnalytics` | ⚠️ I6-1 |
| 23 | GET | `/alerts` | `AlertItem[]` | ⚠️ I6-3 |
| 24 | POST | `/alerts/{id}/actions` | — | ⬜ I6-3 |
| 25 | GET | `/knowledge/documents` | `KnowledgeDocument[]` | ⚠️ I2-7 |
| 26 | GET | `/knowledge/documents/{id}` | `KnowledgeDocument` | ⬜ I2-7 |
| 27 | GET | `/knowledge/search` | `KnowledgeHit[]` | ⚠️ I2-7 |
| 28 | GET | `/knowledge-tasks` | `KnowledgeTask[]` | ⚠️ I3-5 |
| 29 | POST | `/knowledge-tasks/{id}/decision` | — | ⬜ I3-5 |
| 30 | GET | `/job-standards` | `JobStandard[]` | ⚠️ I3-4 |
| 31 | POST | `/job-standards` | `JobStandard` | ⬜ I3-4 |
| 32 | POST | `/inspection/sessions` | `InspectionSession` | ⬜ I7-1 |
| 33 | GET | `/inspection/sessions` | `InspectionSession[]` | ⚠️ I7-1 |
| 34 | GET | `/inspection/sessions/{id}` | `InspectionSession` | ⬜ I7-1 |
| 35 | POST | `/inspection/sessions/{id}/messages` | `InspectionSession` | ⬜ I7-2 |

**后端额外提供（前端未调用，允许存在）**：`GET /healthz`（部署探针）、`GET /admin/whoami`（RBAC 自检）。

---

## 3. 关键 payload

### 3.1 登录

```http
POST /api/v1/auth/login
Content-Type: application/json

{"username": "worker01", "password": "Kb@123456"}
```

```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIs...",
  "token_type": "bearer",
  "user": {"id": 1, "username": "worker01", "display_name": "李工（一线）", "role": "employee"}
}
```

### 3.2 能力矩阵

```http
GET /api/v1/capabilities?refresh=false
```

```json
{
  "llm": false,
  "vlm": false,
  "embedding": false,
  "internet": false,
  "search_mode": "KEYWORD_ONLY",
  "storage_mode": "LOCAL",
  "queue_mode": "SYNC",
  "messages": [
    "生成模型未配置（KB_LLM_API_KEY 为空），当前只能返回检索证据",
    "向量服务不可用，已降级为关键词检索（KEYWORD_ONLY）",
    "受控联网检索未启用，仅使用内部知识"
  ]
}
```

### 3.3 诊断结果（三方案，I4 实现）

```json
{
  "answer_type": "AI_ASSISTED",
  "search_mode": "VECTOR",
  "candidates": [
    {
      "rank_no": 1,
      "strategy": "TOP_CASE",
      "confidence": "HIGH",
      "fault_identification": {"fault_type": "通信类", "fault_name": "通信连接失败", "confidence": 0.82},
      "steps": [{"sequence": 1, "action": "检查网线与交换机端口", "expected": "指示灯常亮", "risk_level": "S1"}],
      "sources": [{"document_id": 12, "chunk_id": 345, "title": "AC-9000 维护手册", "source_locator": "p.12 §3.2", "excerpt": "…"}],
      "similar_cases": [{"case_id": 7, "case_no": "KB-2025-0117", "similarity": 0.88, "verified": true}]
    },
    {"rank_no": 2, "strategy": "ALT_CAUSE", "confidence": "MEDIUM"},
    {"rank_no": 3, "strategy": "FALLBACK", "confidence": "LOW"}
  ],
  "steps": ["与 candidates[0].steps 相同，向后兼容老界面"],
  "sources": ["…"],
  "safety_notice": "涉及断电作业，请确认后再执行",
  "clarification": null
}
```

### 3.4 反馈（二元模型，I5 实现）

```json
{
  "verdict": "SOLVED_WITH_2",
  "selected_candidate": 2,
  "status": "RESOLVED",
  "problem_detail": "",
  "issue_type": "TEST",
  "actual_steps": "更换网线后恢复",
  "duration_minutes": 15,
  "attachment_ids": [],
  "used_case_ids": [7],
  "high_risk_executed": false,
  "technical_confirmer": "",
  "submit_for_review": false
}
```

校验规则：`SOLVED_WITH_n` → `1 ≤ n ≤ 候选数` 且 `status=RESOLVED`；`NOT_SOLVED` → `problem_detail` 非空。

---

## 4. 契约纪律

1. **改接口的正确顺序**：先看 `types.ts` → 再改后端 → 跑 `api_contract_diff.py` → 确认 0 阻断差异 → 提交。
2. **占位接口**：只在 `app_env != 'prod'` 挂载，响应头带 `X-KB-Scaffold: empty`；实现真实功能时从 `scaffold.py` 删除对应路由。
3. **禁止**：后端单方面改字段名、把必填变可选、把数组改成对象（前端 `asArray()` 虽兼容但契约会失稳）。
4. **错误必须走统一体**：不要用裸 `{"detail": "..."}` 之外的自定义结构，全站只认 `{code, message, detail, trace_id}`。

---

## 5. 自检命令

```powershell
cd D:\知识库\fault-kb

# 生成/刷新差异报告
.\.venv\Scripts\python.exe scripts\api_contract_diff.py

# 有阻断级差异则退出码 1（可挂 CI）
.\.venv\Scripts\python.exe scripts\api_contract_diff.py --check

# 看一眼报告
Get-Content docs\api-contract-diff.md -TotalCount 40
```
