# apps/worker · 工人端（占位）

> 归属：**P0-8 前端骨架**。P0-1 只固定目录形态，避免后续挪动。

规划技术栈：Vue 3 + TypeScript + Vite + Pinia + Vue Router + **Vant 4**（移动优先，触控目标 ≥48px）。
构建产物独立于管理端（设计 5.1：双构建产物、双 audience，管理端代码不得进入工人包）。

落地时需要：

- `package.json`（name: `@fault-kb/worker`，scripts: `dev` / `build` / `lint` / `typecheck` / `test`）
- `vite.config.ts`、`index.html`、`src/main.ts`、`src/App.vue`
- `src/stores/{auth,chat,upload}.ts`
- `src/views/{Login,Chat,Session,History,Profile}.vue`
- `src/components/{AskBox,ImagePicker,CandidateCard,CitationSheet,FeedbackBar}.vue`

一旦此目录出现 `package.json`，根 `scripts/check.ps1` 与 CI 的 `web` job 会自动启用。
