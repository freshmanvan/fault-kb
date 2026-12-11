-- =============================================================================
-- 099_verify.sql —— I0-1 验收自检
-- 执行身份：超级用户或应用角色均可
-- 连接目标：kb 库
-- 执行方式：psql -U postgres -d kb -f 099_verify.sql
--
-- 说明：
--   1) \echo 输出保持纯 ASCII，避免 Windows 控制台编码不一致导致乱码；
--      中文解释只写在注释里。
--   2) PostgreSQL 16 已移除 lc_collate / lc_ctype 服务器参数，
--      排序规则需从 pg_database.datcollate / datctype 读取。
-- =============================================================================

\encoding UTF8
\set ON_ERROR_STOP on

\echo '========== 1) database / role / encoding =========='
SELECT current_database()                          AS database,
       current_user                                AS connected_as,
       current_setting('server_version')           AS pg_version,
       current_setting('server_encoding')          AS encoding,
       d.datcollate                                AS collate,
       d.datctype                                  AS ctype,
       pg_get_userbyid(d.datdba)                   AS db_owner
FROM pg_database d
WHERE d.datname = current_database();

\echo '========== 2) extensions (vector / pg_trgm / ltree required) =========='
SELECT extname, extversion
FROM pg_extension
ORDER BY extname;

SELECT CASE WHEN COUNT(*) = 0 THEN '[OK] all three extensions installed'
            ELSE '[FAIL] missing: ' || string_agg(need, ', ')
       END AS extension_check
FROM (VALUES ('vector'), ('pg_trgm'), ('ltree')) AS t(need)
WHERE need NOT IN (SELECT extname FROM pg_extension);

\echo '========== 3) pgvector basic ops =========='
SELECT '[1,2,3]'::vector <=> '[1,2,4]'::vector       AS cosine_distance,
       vector_dims('[0.1,0.2,0.3]'::vector)          AS dims,
       '[1,2,3]'::vector + '[1,1,1]'::vector         AS plus_op;

-- 1024 维（bge-m3 目标维度）构造与比较
SELECT vector_dims(('[' || repeat('0.01,', 1023) || '0.01]')::vector) AS dims_1024,
       ('[' || repeat('0.01,', 1023) || '0.01]')::vector <=>
       ('[' || repeat('0.02,', 1023) || '0.02]')::vector              AS dist_1024;

DO $$
BEGIN
    IF vector_dims(('[' || repeat('0.01,', 1023) || '0.01]')::vector) = 1024 THEN
        RAISE NOTICE '[OK] 1024-dim vector works (bge-m3 dimension)';
    ELSE
        RAISE EXCEPTION '[FAIL] 1024-dim vector construction failed';
    END IF;
END $$;

\echo '========== 4) HNSW index capability (temp table, auto dropped) =========='
DO $$
BEGIN
    CREATE TEMP TABLE _v_probe (id int, embedding vector(1024));
    INSERT INTO _v_probe (id, embedding)
    SELECT i, ('[' || repeat('0.01,', 1023) || '0.01]')::vector
    FROM generate_series(1, 100) AS i;
    CREATE INDEX ON _v_probe USING hnsw (embedding vector_cosine_ops);
    RAISE NOTICE '[OK] HNSW(vector_cosine_ops) index can be created';
    DROP TABLE _v_probe;
END $$;

\echo '========== 5) zh full-text base (jieba tokens + simple config) =========='
SELECT to_tsvector('simple', '通信 连接 失败 网口') @@ to_tsquery('simple', '连接') AS ts_match,
       similarity('通信连接失败', '通信连接异常')                                  AS trigram_similarity;

\echo '========== 6) key settings =========='
SELECT name, setting, unit
FROM pg_settings
WHERE name IN ('shared_buffers', 'work_mem', 'maintenance_work_mem', 'random_page_cost', 'max_connections')
ORDER BY name;

\echo '========== 7) audit_log append-only triggers (migration 0002) =========='
SELECT t.tgname                                  AS trigger_name,
       pg_get_triggerdef(t.oid)                  AS definition
FROM pg_trigger t
JOIN pg_class c ON c.oid = t.tgrelid
WHERE c.relname = 'audit_log' AND NOT t.tgisinternal
ORDER BY t.tgname;

SELECT CASE WHEN COUNT(*) >= 2 THEN '[OK] audit_log is append-only guarded'
            ELSE '[WARN] missing append-only trigger: run alembic upgrade head'
       END AS audit_guard_check
FROM pg_trigger t
JOIN pg_class c ON c.oid = t.tgrelid
WHERE c.relname = 'audit_log' AND NOT t.tgisinternal;

\echo ''
\echo '[DONE] if no FAIL above, the database part of I0-1 passes'
