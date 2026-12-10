-- =============================================================================
-- 002_extensions.sql —— 安装数据库扩展
-- 执行身份：超级用户（postgres）
--           ★ pgvector 的 control 文件没有 trusted 标记，普通角色装不了
-- 连接目标：kb 库
-- 执行方式：psql -U postgres -d kb -f 002_extensions.sql
-- 幂等：可重复执行
-- =============================================================================

\encoding UTF8
\set ON_ERROR_STOP on

-- 向量检索：document_chunk.embedding vector(1024) + HNSW 索引
CREATE EXTENSION IF NOT EXISTS vector;

-- 模糊匹配 / 错别字兜底（型号、编号、口语化描述）
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- 故障分类树（路径查询）
CREATE EXTENSION IF NOT EXISTS ltree;

-- -----------------------------------------------------------------------------
-- 权限：PG 15+ 起 public schema 归 pg_database_owner，kb 作为库主本身可建表；
-- 这里显式授权兜底，避免部署时因属主差异报 permission denied
-- -----------------------------------------------------------------------------
GRANT USAGE, CREATE ON SCHEMA public TO kb;

-- -----------------------------------------------------------------------------
-- 输出结果
-- -----------------------------------------------------------------------------
\echo ''
\echo '--- installed extensions ---'
SELECT extname, extversion FROM pg_extension ORDER BY extname;

\echo '--- vector self-test (cosine distance) ---'
SELECT '[1,2,3]'::vector <=> '[1,2,4]'::vector AS cosine_distance;

\echo ''
\echo '[OK] 002 done: extensions ready (make sure vector is listed above)'
