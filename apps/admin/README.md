# apps/admin · 管理端（占位）

> 归属：**P0-8 前端骨架**。P0-1 只固定目录形态。

规划技术栈：Vue 3 + TypeScript + Vite + Pinia + Vue Router + **Element Plus** + ECharts 5（桌面优先）。
与工人端共享 `packages/ui` 与 `packages/api-client`，但**独立构建、独立发布、独立鉴权域**（设计 5.1 / 13.1）。

落地时需要：

- `package.json`（name: `@fault-kb/admin`，scripts: `dev` / `build` / `lint` / `typecheck` / `test`）
- 视图：Dashboard / ReviewQueue / ReviewDetail / Cases / Documents / ImageWorkbench / Conversations / AuditLog / Users
- 组件：`AnnotationCanvas`、`ChunkTracePanel`、`AccuracyChart`、`RevisionDiff`、`LinkEditor`

一旦此目录出现 `package.json`，根门禁与 CI 的 `web` job 自动启用。
