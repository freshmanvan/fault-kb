# 仓库内文档索引

| 文档 | 状态 | 说明 |
|---|---|---|
| 《智能诊断故障知识库系统·最终实施方案 v2.0》 | ✅ **基线** | 位于 `D:\知识库`，实施与验收的唯一依据（含 API 契约、三方案模型、分级降级矩阵） |
| 《智能诊断故障知识库系统·实施计划表 v2.0》 | ✅ **基线** | 位于 `D:\知识库`，迭代 I0~I8 + 四道决策门 |
| `api-contract-diff.md` | 🔄 **自动生成** | OpenAPI ↔ 前端 TS 契约差异报告（I0-6），每次改接口后重跑 |
| `p0-1-report.md` | ⚠️ 部分失效 | 仓库 / CI / 门禁建立过程的记录，仍有参考价值；任务编号已被 I0~I8 取代 |
| `p0-2-runbook.md` | ⚠️ 部分失效 | **Garnet / Memurai / Celery 部分作废**（v2.0 改为 PostgreSQL 队列，无需 Redis）；PostgreSQL / MinIO / Caddy / NSSM 步骤仍有效 |

## 契约比对（每次改接口都要跑）

```powershell
cd D:\知识库\fault-kb
.venv\Scripts\python.exe scripts\api_contract_diff.py           # 生成 docs/api-contract-diff.md
.venv\Scripts\python.exe scripts\api_contract_diff.py --check   # 有阻断级差异则退出码 1（可挂进 CI）
```

比对口径：以 `apps/src/api/{index,types}.ts` 为**契约权威**，逐字段核对字段名 / 类型类别 / 可空性。
联合类型与 `unknown` 标为「需人工确认」，避免误报；请求体、状态码、错误体不在范围内。

## 当前阶段

**I0 环境与契约冻结**（见计划表 v2.0 第 3 章）：

1. PostgreSQL 16 + pgvector + `pg_trgm` / `ltree`
2. MinIO 三桶 `raw` / `thumb` / `export`
3. Caddy 反代 `/api/*` → `127.0.0.1:8000`
4. `GET /api/v1/capabilities` 返回降级矩阵
5. OpenAPI 与 `apps/src/api/types.ts` 差异核对
6. 服务 NSSM 注册 + 整机重启自启

自检命令：

```powershell
powershell -ExecutionPolicy Bypass -File scripts\services-status.ps1   # 依赖连通性
powershell -ExecutionPolicy Bypass -File scripts\check.ps1             # 代码门禁
```

## 关键约定

- **前端不可改动**：接口差异一律改后端；契约以 `apps/src/api/types.ts` 为准。
- **脚本必须 UTF-8 with BOM**：PowerShell 5.1 无 BOM 会按 ANSI 解析中文而报语法错。
- **装完即冻结**：不做在线升级，版本由 `deployment.lock` 固化。
