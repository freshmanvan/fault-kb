# 文档索引

> 需求与验收的唯一依据是**方案 v2.0** 与**实施计划表 v2.1**。权威副本在仓库外 `D:\知识库`，
> 本仓库 `docs/baseline/` 下另存快照，便于在 git 历史里追溯"当期代码对应哪版需求"
> （同步规则见 [baseline/README.md](baseline/README.md)）。

## 本仓库文档

| 文档 | 内容 |
|---|---|
| [01-tech-stack.md](01-tech-stack.md) | 前后端技术栈、版本理由、刻意不引入的组件、依赖清单 |
| [02-architecture.md](02-architecture.md) | 分层架构图、目录职责、诊断时序、三方案流程、能力降级矩阵、ER 图、部署拓扑 |
| [03-api-contract.md](03-api-contract.md) | API 通用约定、35 个端点状态表、关键 payload、状态枚举、契约纪律 |
| [04-usage.md](04-usage.md) | 开发者日常：起服务、脚本清单、数据库操作、测试、加接口/改表的标准动作、排错速查 |
| [05-install-deploy.md](05-install-deploy.md) | 安装部署：软件与包清单、数据库初始化、`.env`、MinIO/Caddy/服务化、验收清单 |
| [06-audit-checklist.md](06-audit-checklist.md) | 审计：动作登记表、事务语义、敏感操作清单、新增埋点四步 |
| [api-contract-diff.md](api-contract-diff.md) | **自动生成**：OpenAPI ↔ 前端 TS 逐字段差异报告 |
| [baseline/](baseline/) | **需求基线快照**：方案 v2.0、实施计划表 v2.1（权威副本在 `D:\知识库`） |

## 当前阶段

**I1 完成（含审计），I0 收尾，准备进入 I2（知识库导入 → 切片 → 检索）**

| 迭代 | 状态 |
|---|---|
| I0-1 PostgreSQL + pgvector + 调优 | ✅ |
| I0-4/0-5 统一错误体 + trace_id + `/capabilities` | ✅ |
| I0-6 契约比对脚本 | ✅ |
| I1-1 30 张表 + Alembic 迁移 | ✅ |
| I1-2 种子数据（账号/阈值/字典/预警规则） | ✅ |
| I1-3/1-4 登录鉴权 + RBAC | ✅ |
| I1-5 审计封装 + 埋点清单（append-only 触发器） | ✅ |
| I0-2 MinIO 三桶 + 存储抽象（LOCAL/MINIO） | ✅ |
| I0-3 Caddy 反代 / `KB_SERVE_STATIC` 同源托管 | ✅ |
| I0-7 开机自启（kb-api / kb-minio / kb-caddy 已注册） | ✅ 待重启验证 |
| I2 Word 导入 → 切片 → 检索 | ⬜ 下一步 |
| I3~I7 案例 / 诊断三方案 / 闭环 / 统计 / 点检 | ⬜ |

## 自检命令

```powershell
cd D:\知识库\fault-kb

powershell -ExecutionPolicy Bypass -File scripts\check.ps1            # 代码门禁
powershell -ExecutionPolicy Bypass -File scripts\services-status.ps1  # 依赖连通性
.\.venv\Scripts\python.exe scripts\api_contract_diff.py --check       # 契约对齐
```

## 三条铁律

1. **前端不可改动**：接口差异一律改后端，契约权威是 `apps/src/api/types.ts`。
2. **脚本必须 UTF-8 with BOM**：PowerShell 5.1 无 BOM 会按 ANSI 解析中文而报语法错。
3. **装完即冻结**：不做在线升级，版本由 `deployment.lock` 固化。
