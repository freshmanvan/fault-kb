-- =============================================================================
-- 099_verify.sql —— I0-1 验收自检
-- 执行身份：超级用户或应用角色均可
-- 连接目标：kb 库
-- 执行方式：psql -U postgres -d kb -f 099_verify.sql
-- =============================================================================

\encoding UTF8
\set ON_ERROR_STOP on

\echo '========== 1) 库与角色 =========='
SELECT current_database()                          AS database,
       current_user                                AS connected_as,
       current_setting('server_version')           AS pg_version,
       current_setting('server_encoding')          AS encoding,
       current_setting('lc_collate')               AS collate;

\echo '========== 2) 扩展（必须有 vector / pg_trgm / ltree） =========='
SELECT extname, extversion
FROM pg_extension
ORDER BY extname;

SELECT CASE WHEN COUNT(*) = 3 THEN '[OK] 三个扩展齐全'
            ELSE '[FAIL] 缺少扩展：' || string_agg(need, ', ')
       END AS extension_check
FROM (VALUES ('vector'), ('pg_trgm'), ('ltree')) AS t(need)
WHERE need NOT IN (SELECT extname FROM pg_extension);

\echo '========== 3) pgvector 功能自检 =========='
-- 向量运算：余弦距离 / 维度 / 类型
SELECT '[1,2,3]'::vector <=> '[1,2,4]'::vector       AS cosine_distance,
       vector_dims('[0.1,0.2,0.3]'::vector)          AS dims,
       '[1,2,3]'::vector + '[1,1,1]'::vector         AS plus_op;

-- 目标维度必须是 1024（bge-m3）
DO $$
DECLARE
    d int;
BEGIN
    SELECT vector_dims(('[' || repeat('0.01,', 1023) || '0.01]')::vector) INTO d;
    IF d <> 1024 THEN
        RAISE EXCEPTION '[FAIL] 1024 维向量构造失败，实际 %', d;
    END IF;
    RAISE NOTICE '[OK] 1024 维向量可用（bge-m3 维度）';
END $$;

\echo '========== 4) HNSW 索引能力（建临时表验证后自动清理） =========='
DO $$
BEGIN
    CREATE TEMP TABLE _v_probe (id int, embedding vector(1024));
    INSERT INTO _v_probe
    SELECT i, array_fill(0.01::real, ARRAY[1024])::vector
    FROM generate_series(1, 100) AS i;
    CREATE INDEX ON _v_probe USING hnsw (embedding vector_cosine_ops);
    RAISE NOTICE '[OK] HNSW(vector_cosine_ops) 索引可创建';
    DROP TABLE _v_probe;
END $$;

\echo '========== 5) 中文与全文检索基础 =========='
-- 应用层用 jieba 分词后写入 tsvector('simple')，这里验证 simple 配置可用
SELECT to_tsvector('simple', '通信 连接 失败 网口') @@ to_tsquery('simple', '连接') AS ts_match;
SELECT similarity('通信连接失败', '通信连接异常')                                  AS trigram_similarity;

\echo '========== 6) 关键参数 =========='
SELECT name, setting, unit
FROM pg_settings
WHERE name IN ('shared_buffers', 'work_mem', 'maintenance_work_mem', 'random_page_cost', 'max_connections')
ORDER BY name;

\echo ''
\echo '[DONE] 若上面没有 FAIL，I0-1 的数据库部分即通过'
