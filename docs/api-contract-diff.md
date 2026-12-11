# API 契约差异报告（I0-6）

> 生成方式：`.venv\Scripts\python.exe scripts\api_contract_diff.py`
> 数据来源：前端 `apps/src/api/{index,types}.ts`（契约权威）+ 后端 `GET /openapi.json`

- 前端调用端点：**35** 个
- 后端已实现端点：**14** 个
- 已对齐：**12** 个 ｜ 待实现：**23** 个

## 1. 已对齐端点的字段比对

### `POST /api/v1/auth/login`

- 未在脚本 `IMPLEMENTED_MAP` 中登记对应前端类型 → **待补充映射**

### `GET /api/v1/auth/me`

- 未在脚本 `IMPLEMENTED_MAP` 中登记对应前端类型 → **待补充映射**

### `GET /api/v1/capabilities`

- 前端类型：`Capabilities`（8 字段）｜ 后端响应：8 字段
- ✅ **完全一致**（字段名、类型、可空性均匹配）

### `GET /api/v1/cases`

- 未在脚本 `IMPLEMENTED_MAP` 中登记对应前端类型 → **待补充映射**

### `GET /api/v1/review-tasks`

- 未在脚本 `IMPLEMENTED_MAP` 中登记对应前端类型 → **待补充映射**

### `GET /api/v1/analytics/faults`

- 未在脚本 `IMPLEMENTED_MAP` 中登记对应前端类型 → **待补充映射**

### `GET /api/v1/alerts`

- 未在脚本 `IMPLEMENTED_MAP` 中登记对应前端类型 → **待补充映射**

### `GET /api/v1/knowledge/documents`

- 未在脚本 `IMPLEMENTED_MAP` 中登记对应前端类型 → **待补充映射**

### `GET /api/v1/knowledge/search`

- 未在脚本 `IMPLEMENTED_MAP` 中登记对应前端类型 → **待补充映射**

### `GET /api/v1/knowledge-tasks`

- 未在脚本 `IMPLEMENTED_MAP` 中登记对应前端类型 → **待补充映射**

### `GET /api/v1/job-standards`

- 未在脚本 `IMPLEMENTED_MAP` 中登记对应前端类型 → **待补充映射**

### `GET /api/v1/inspection/sessions`

- 未在脚本 `IMPLEMENTED_MAP` 中登记对应前端类型 → **待补充映射**

## 2. 后端待实现端点（前端已在调用）

| # | 方法 | 路径 | 前端期望返回类型 | 归属迭代 |
|---|---|---|---|---|
| 1 | POST | `/api/v1/files` | `FileRecord` | I2-5 |
| 2 | POST | `/api/v1/imports/word` | `ImportTask` | I2-5 |
| 3 | GET | `/api/v1/imports/{id}` | `ImportTask` | I2-5 |
| 4 | POST | `/api/v1/cases` | `FaultCase` | I3-1~I3-3 |
| 5 | GET | `/api/v1/cases/{id}` | `FaultCase` | I3-1~I3-3 |
| 6 | PUT | `/api/v1/cases/{id}` | `FaultCase` | I3-1~I3-3 |
| 7 | POST | `/api/v1/cases/{id}/reviews` | `—` | I3-1~I3-3 |
| 8 | POST | `/api/v1/cases/{id}/publish` | `—` | I3-1~I3-3 |
| 9 | POST | `/api/v1/cases/{id}/archive` | `—` | I3-1~I3-3 |
| 10 | GET | `/api/v1/documents/{id}` | `DocumentDetail` | I2-7 |
| 11 | POST | `/api/v1/diagnosis/sessions` | `DiagnosisSession` | I4-1~I4-9 |
| 12 | POST | `/api/v1/diagnosis/sessions/{id}/analyze` | `DiagnosisSession` | I4-1~I4-9 |
| 13 | GET | `/api/v1/diagnosis/sessions/{id}` | `DiagnosisSession` | I4-1~I4-9 |
| 14 | POST | `/api/v1/diagnosis/sessions/{id}/messages` | `DiagnosisSession` | I4-1~I4-9 |
| 15 | POST | `/api/v1/diagnosis/sessions/{id}/feedback` | `ReviewTask` | I4-1~I4-9 |
| 16 | POST | `/api/v1/review-tasks/{id}/decision` | `—` | I5-3 |
| 17 | POST | `/api/v1/alerts/{id}/actions` | `—` | I6-3 |
| 18 | GET | `/api/v1/knowledge/documents/{id}` | `KnowledgeDocument` | I2-7/I3-5 |
| 19 | POST | `/api/v1/knowledge-tasks/{id}/decision` | `JobStandard` | I2-7/I3-5 |
| 20 | POST | `/api/v1/job-standards` | `JobStandard` | I3-4 |
| 21 | POST | `/api/v1/inspection/sessions` | `InspectionSession` | I7-1/I7-2 |
| 22 | GET | `/api/v1/inspection/sessions/{id}` | `InspectionSession` | I7-1/I7-2 |
| 23 | POST | `/api/v1/inspection/sessions/{id}/messages` | `InspectionSession` | I7-1/I7-2 |

## 3. 后端已实现但前端未调用

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/v1/admin/whoami` | — |
| GET | `/api/v1/healthz` | 健康检查，供部署探针使用 |

## 4. 类型映射说明（判读差异前先看这里）

| 前端 TS | 后端 OpenAPI | 是否视为一致 |
|---|---|---|
| `string` | `type: string` | ✅ |
| `number` / `number \| string` | `type: integer` / `number` | ✅（ID 常用 bigint，序列化为数字） |
| `boolean` | `type: boolean` | ✅ |
| `T[]` / `Array<T>` | `type: array` | ✅（仅比数组类别，不比元素） |
| `Record<string, unknown>` / 内联对象 | `type: object` / `$ref` | ✅ |
| 联合类型（如 `string \| FaultIdentification`） | 任意 | ⚠️ 需人工确认 |
| `unknown` / `any` | 任意 | ⚠️ 需人工确认 |

> 该脚本只做**响应体**比对（请求体与前端一致即可，由后端按 Pydantic 校验）；
> 查询参数、状态码、错误体不在本报告范围，错误体格式见 `app/core/errors.py`。

- **阻断级差异合计：0 处**

