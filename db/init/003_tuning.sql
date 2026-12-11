-- =============================================================================
-- 003_tuning.sql —— 参数调优（可选，建议在 I0-1 就做）
-- 执行身份：超级用户（postgres）
-- 连接目标：postgres 库
-- 执行方式：psql -U postgres -d postgres -f 003_tuning.sql
-- 幂等：可重复执行（ALTER SYSTEM 覆盖写）
--
-- ⚠️ 下面的取值按 **64 GB 内存 / 12 核 / NVMe** 配置（见方案 12.2 资源基线）。
--    内存不同的机器请按比例调整：
--      shared_buffers      ≈ 内存 × 12.5%
--      effective_cache_size ≈ 内存 × 37.5%
--      work_mem            ≈ 内存 × 0.1%
--      maintenance_work_mem ≈ 内存 × 3%
-- =============================================================================

\encoding UTF8
\set ON_ERROR_STOP on

-- 缓冲池：默认 128MB 太小，HNSW 检索与业务查询都会受影响
ALTER SYSTEM SET shared_buffers = '8GB';                -- ⚠️ 需要重启服务生效
ALTER SYSTEM SET effective_cache_size = '24GB';
ALTER SYSTEM SET work_mem = '64MB';
-- 建 HNSW 索引时用（15 万 chunk 建索引，明显快于默认 64MB）
-- ⚠️ 上限是 2097151 kB（约 2GB - 1kB），写 '2GB' 会报
--    "2097152 kB exceeds maximum 2097151 kB"，所以用 1900MB
ALTER SYSTEM SET maintenance_work_mem = '1900MB';
-- NVMe：随机读接近顺序读
ALTER SYSTEM SET random_page_cost = 1.1;
-- ⚠️ Windows 没有 posix_fadvise()，effective_io_concurrency 必须为 0
--    否则报：platform lacks posix_fadvise() -> must be set to 0
ALTER SYSTEM SET effective_io_concurrency = 0;
ALTER SYSTEM SET max_parallel_maintenance_workers = 4;
ALTER SYSTEM SET wal_compression = 'on';

-- 服务器端消息用英文（ASCII）：彻底避免中文消息在 Windows 控制台乱码
-- （这是服务器侧 lc_messages，不是客户端；pg_reload_conf() 即可生效）
ALTER SYSTEM SET lc_messages = 'C';

-- 慢查询留痕（>1s）
ALTER SYSTEM SET log_min_duration_statement = '1000';
ALTER SYSTEM SET log_line_prefix = '%m [%p] %q%u@%d ';

-- 除 shared_buffers 外，其余参数 reload 即可生效
SELECT pg_reload_conf();

\echo ''
\echo '--- current settings ---'
SELECT name, setting, unit, pending_restart
FROM pg_settings
WHERE name IN (
    'shared_buffers', 'effective_cache_size', 'work_mem', 'maintenance_work_mem',
    'random_page_cost', 'effective_io_concurrency', 'max_parallel_maintenance_workers',
    'wal_compression', 'log_min_duration_statement', 'lc_messages', 'max_connections'
)
ORDER BY name;

\echo ''
\echo '[OK] 003 完成：pending_restart = t 的项（如 shared_buffers）需重启 PostgreSQL 服务'
