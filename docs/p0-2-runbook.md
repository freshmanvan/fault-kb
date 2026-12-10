# P0-2 · 运行时骨架 Runbook（Windows 原生 Plan A）

> ⚠️ **已被《最终实施方案 v2.0》取代（部分失效）**：v2.0 已取消 Redis/Garnet（任务队列改用 PostgreSQL `SKIP LOCKED`），并降级为「MVP 只装 PostgreSQL」。本文件中 PostgreSQL / MinIO / Caddy / NSSM 的步骤仍然有效，**凡是 Garnet、Memurai、Celery、Redis 的段落请忽略**，以方案第 2.4 节「分级降级矩阵」为准。

> 对应设计 v1.5 / 14.1-W（Windows 落地路径）｜ 目标：**一天内**把 4 个依赖跑起来并接入 `/healthz`
> 原则：全部原生 Windows 服务，**不用 Docker**；数据与程序分离（程序在 `D:\知识库\fault-kb`，数据在 `D:\kb-data`）

---

## 0. 端口与目录规划（先定，避免后面撞端口）

| 服务 | 端口 | 程序位置 | 数据目录 |
|---|---|---|---|
| PostgreSQL 16 | 5432 | `C:\Program Files\PostgreSQL\16` | `D:\kb-data\pg` |
| Garnet（或 Memurai） | 6379 | `D:\kb-svc\garnet` | `D:\kb-data\redis`（AOF） |
| MinIO | 9000（API）/ 9001（控制台） | `D:\kb-svc\minio` | `D:\kb-data\minio` |
| Caddy | 8080（开发）/ 443（上线） | `D:\kb-svc\caddy` | `D:\kb-data\caddy`（日志） |
| API（uvicorn） | 8000 | `D:\知识库\fault-kb` | — |
| 推理服务（P0-10） | 8001 / 8002 / 8003 | `D:\kb-svc\infer` | — |

> 统一约定：**程序放 `D:\kb-svc`，数据放 `D:\kb-data`**。好处是升级/重装程序不影响数据，备份只备份 `D:\kb-data`。

---

## 1. PostgreSQL 16（必须，且是唯一的硬骨头）

### 1.1 安装

1. 下载 **EDB PostgreSQL 16 Windows x86-64 安装包**（postgresql-16.x-windows-x64.exe）
2. 安装时勾选 **Command Line Tools**（后续建库/装扩展要用 psql）
3. 数据目录改成 `D:\kb-data\pg`（安装器可直接指定）
4. 端口 5432，超级用户 `postgres` 设强密码
5. 编码必须是 **UTF8**；Locale 建议 `Chinese (Simplified)_China.936` 或 `C`

### 1.2 建库与用户

```powershell
$env:PGPASSWORD='<postgres密码>'
& "C:\Program Files\PostgreSQL\16\bin\psql.exe" -U postgres -c "CREATE USER kb WITH PASSWORD 'kb_dev_pwd';"
& "C:\Program Files\PostgreSQL\16\bin\psql.exe" -U postgres -c "CREATE DATABASE kb OWNER kb ENCODING 'UTF8';"
```

### 1.3 装扩展（**pgvector 是风险点**）

```sql
-- 内置即可用（EDB 安装包自带 contrib）
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS ltree;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- 需要额外安装：pgvector
CREATE EXTENSION IF NOT EXISTS vector;   -- 报错说明 pgvector 还没装
```

**pgvector 的三条落地路径（按顺序尝试）**

| 方案 | 做法 | 成本 | 风险 |
|---|---|---|---|
| **A. 预编译 dll** | 找 PG 16 + x64 的 `vector.dll`，复制到 `C:\Program Files\PostgreSQL\16\lib\`，同时把 `vector.control` / `vector--*.sql` 放进 `share\extension\`，再 `CREATE EXTENSION vector` | 30 分钟 | 版本/编译器不匹配会加载失败（报 `could not load library`） |
| **B. 源码 nmake**（官方路径） | 装 **Visual Studio Build Tools**（C++ 工作负载）→ `set PGROOT=C:\Program Files\PostgreSQL\16` → `nmake /F Makefile.win` → `nmake /F Makefile.win install` | 1~2 小时 | 需要 MSVC；官方文档对 Windows 有专门说明 |
| **C. 换分发** | 用带 pgvector 的 Windows 打包版（国内有整合包），或临时把 PG 放进 WSL2（与"纯原生"冲突，仅作退路） | 30 分钟 | 引入非官方来源，合规上要评审 |

> ⚠️ **决策规则（写死，避免拖延）**：方案 A 半小时无果 → 直接上 B；B 一天内仍不通 → 上报按 Plan B（WSL2 + apt 版 pgvector）重评。**不允许"边做业务边等扩展"**，因为 P0-6 的 schema 里 `vector(1024)` 是核心列。

### 1.4 验证

```powershell
Set-Location D:\知识库\fault-kb
.\.venv\Scripts\python.exe -c "import socket;s=socket.create_connection(('127.0.0.1',5432),3);print('pg port OK');s.close()"
& "C:\Program Files\PostgreSQL\16\bin\psql.exe" -U kb -d kb -c "SELECT extname FROM pg_extension ORDER BY 1;"
```

预期能看到 `ltree / pg_trgm / plpgsql / uuid-ossp / vector`。

---

## 3. MinIO（对象存储）

```powershell
# 下载 minio.exe + mc.exe 到 D:\kb-svc\minio
$env:MINIO_ROOT_USER='kbadmin'
$env:MINIO_ROOT_PASSWORD='<强密码>'
D:\kb-svc\minio\minio.exe server D:\kb-data\minio --address ":9000" --console-address ":9001"
```

建桶（raw / thumb / export）：

```powershell
D:\kb-svc\minio\mc.exe alias set local http://127.0.0.1:9000 kbadmin '<强密码>'
D:\kb-svc\minio\mc.exe mb local/raw local/thumb local/export
D:\kb-svc\minio\mc.exe ls local
```

**取舍说明**：单机场景下也可以只用本地文件系统（`D:\kb-data\objects\{sha256前两位}\{sha256}`），少一个服务、少一套备份。选 MinIO 的理由是：S3 语义（预签名 URL、分片上传）、将来迁到对象存储/备份机零改造、`mc mirror` 增量备份成熟。**本方案建议保留 MinIO**。

---

## 4. Caddy（反向代理 + 静态托管 + SSE）

开发期最小配置 `D:\kb-svc\caddy\Caddyfile`：

```caddyfile
{
    admin off
    auto_https off        # 内网开发期先走 HTTP；上线再开 HTTPS（tls internal 或单位 CA）
}

:8080 {
    # API 反代（SSE 必须关闭缓冲）
    handle /api/* {
        reverse_proxy 127.0.0.1:8000 {
            flush_interval -1
        }
    }

    # 双前端静态目录（P0-8 后填充）
    handle /worker/* {
        uri strip_prefix /worker
        root * D:\kb-data\static\worker
        file_server
    }
    handle /admin/* {
        uri strip_prefix /admin
        root * D:\kb-data\static\admin
        file_server
    }

    handle {
        respond "fault-kb gateway ok" 200
    }
}
```

启动与验证：

```powershell
D:\kb-svc\caddy\caddy.exe run --config D:\kb-svc\caddy\Caddyfile
# 另开窗口
Invoke-WebRequest http://127.0.0.1:8080/api/healthz -UseBasicParsing | Select-Object -ExpandProperty Content
```

> **上线前要改的**：`auto_https` 打开 + 用单位 CA 或 `tls internal`；此时工人端地址是 `https://<内网IP>/worker/`。工人手机要信任证书，这一步需要 IT 配合分发（提前问，别到上线才问）。

---

## 5. 注册为 Windows 服务（开机自启）

用 **NSSM**（或 WinSW）把 `GarnetServer.exe` / `minio.exe` / `caddy.exe` / `uvicorn` 都注册成服务：

```powershell
# 以管理员 PowerShell 执行（NSSM 放 D:\kb-svc\nssm\nssm.exe）
D:\kb-svc\nssm\nssm.exe install kb-postgres "C:\Program Files\PostgreSQL\16\bin\pg_ctl.exe" "runservice -N kb-postgres -D D:\kb-data\pg -w"
D:\kb-svc\nssm\nssm.exe install kb-minio  "D:\kb-svc\minio\minio.exe" "server D:\kb-data\minio --address :9000 --console-address :9001"
D:\kb-svc\nssm\nssm.exe install kb-caddy  "D:\kb-svc\caddy\caddy.exe" "run --config D:\kb-svc\caddy\Caddyfile"
D:\kb-svc\nssm\nssm.exe install kb-api    "D:\知识库\fault-kb\.venv\Scripts\python.exe" "-m uvicorn app.main:app --host 127.0.0.1 --port 8000 --app-dir D:\知识库\fault-kb\services\api"

# 设置数据目录与日志、开机自启
foreach ($s in 'kb-postgres','kb-redis','kb-minio','kb-caddy','kb-api') { D:\kb-svc\nssm\nssm.exe set $s Start SERVICE_AUTO_START }
```

> MinIO 的 `MINIO_ROOT_USER/PASSWORD` 用 NSSM 的 `AppEnvironmentExtra` 注入，不要写在命令行里（会进进程列表）。

---

## 6. P0-2 验收（DoD）

```powershell
Set-Location D:\知识库\fault-kb
powershell -ExecutionPolicy Bypass -File scripts\services-status.ps1
```

| 检查项 | 通过标准 |
|---|---|
| 端口连通 | 5432 / 6379 / 9000 / 8080 / 8000 全部可连 |
| 扩展 | `vector`、`pg_trgm`、`ltree`、`uuid-ossp` 均已 `CREATE EXTENSION` |
| 桶 | `raw` / `thumb` / `export` 三个桶存在 |
| 网关 | `http://127.0.0.1:8080/api/healthz` 返回 200 且内容与直连 8000 一致 |
| 自启 | **整机重启一次**，上述全部自动恢复（这是"装完即冻结"的前置验证） |
| 数据落盘 | `D:\kb-data` 下有 pg / redis / minio / caddy 四个子目录且重启后数据仍在 |

---

## 7. 本阶段已知风险

| 风险 | 处置 |
|---|---|
| **pgvector 装不上** | 按 §1.3 的 A→B→C 决策规则推进；超期即上报重评 Plan B |
| **Garnet 不兼容某些 Celery 特性** | Celery 只用到基本 list/pubsub/锁；若遇问题，优先换 Memurai 开发版兜底（并登记生产需授权） |
| **NSSM 下 uvicorn 找不到模块** | `--app-dir` 用绝对路径；工作目录设为 `D:\知识库\fault-kb\services\api` |
| **Defender 拖慢数据目录** | 把 `D:\kb-data` 与 `D:\kb-svc` 加入排除（见设计 14.1-W） |
| **端口冲突**（IIS 占 80/443） | 开发期用 8080；上线前与 IT 确认 443 归属 |
