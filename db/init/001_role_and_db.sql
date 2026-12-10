-- =============================================================================
-- 001_role_and_db.sql —— 创建应用角色与应用数据库
-- 执行身份：超级用户（postgres）
-- 连接目标：postgres 库（不是业务库）
-- 执行方式：psql -U postgres -d postgres -v kb_password='<密码>' -f 001_role_and_db.sql
-- 幂等：可重复执行
-- =============================================================================

\encoding UTF8
\set ON_ERROR_STOP on

-- -----------------------------------------------------------------------------
-- 1) 应用角色 kb（幂等：不存在则建，存在则同步密码）
--    用 format(%L) 安全转义密码，避免引号注入
-- -----------------------------------------------------------------------------
SELECT format('CREATE ROLE kb LOGIN PASSWORD %L', :'kb_password')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'kb')
\gexec

SELECT format('ALTER ROLE kb WITH LOGIN PASSWORD %L', :'kb_password')
\gexec

-- 会话/语句超时兜底，防止异常查询拖死连接
ALTER ROLE kb SET statement_timeout = '60s';
ALTER ROLE kb SET idle_in_transaction_session_timeout = '60s';

-- -----------------------------------------------------------------------------
-- 2) 业务库 kb
--    - UTF8：中文与 emoji 必需
--    - template0：只从最干净的模板创建，避免继承模板里的扩展/对象
--    - LC_COLLATE/LC_CTYPE = C：Windows 上 UTF8 + 系统中文 locale 常报
--      "encoding UTF8 does not match locale"，用 C 最稳（排序按 Unicode 码位，
--      业务排序基本都按时间/显式序号，不受影响）
-- -----------------------------------------------------------------------------
SELECT format(
    'CREATE DATABASE kb OWNER kb ENCODING ''UTF8'' TEMPLATE template0 LC_COLLATE ''C'' LC_CTYPE ''C'''
)
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = 'kb')
\gexec

GRANT ALL PRIVILEGES ON DATABASE kb TO kb;

-- -----------------------------------------------------------------------------
-- 3) 输出结果
-- -----------------------------------------------------------------------------
\echo ''
\echo '--- roles ---'
SELECT rolname, rolcanlogin, rolsuper FROM pg_roles WHERE rolname = 'kb';
\echo '--- databases ---'
SELECT datname, pg_encoding_to_char(encoding) AS encoding, datcollate, datctype, pg_get_userbyid(datdba) AS owner
FROM pg_database WHERE datname = 'kb';
\echo ''
\echo '[OK] 001 done: role kb and database kb are ready'
