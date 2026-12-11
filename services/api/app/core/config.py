"""配置中心（方案 12 / 2.4）。

原则：**任何可变项都不硬编码**——阈值、模型名、base_url、开关全部来自环境变量或 `.env`。

`.env` 查找顺序（后者覆盖前者）：
1. `services/api/.env`（服务目录，**与启动时的工作目录无关**，推荐放这里）
2. `<当前工作目录>/.env`（兼容从仓库根启动时的覆盖）
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# services/api/app/core/config.py -> services/api
SERVICE_DIR = Path(__file__).resolve().parents[2]

VisionFallbackMode = Literal["off", "on_demand", "always"]
SearchMode = Literal["AUTO", "HYBRID", "VECTOR", "KEYWORD_ONLY"]
StorageMode = Literal["LOCAL", "MINIO"]
QueueMode = Literal["SYNC", "QUEUE"]


class Settings(BaseSettings):
    """运行时配置。环境变量优先级高于 `.env`。"""

    model_config = SettingsConfigDict(
        env_file=(str(SERVICE_DIR / ".env"), ".env"),
        env_file_encoding="utf-8",
        env_prefix="KB_",
        extra="ignore",
    )

    # --- 基础 ---
    app_env: Literal["dev", "staging", "prod"] = "dev"
    app_version: str = "0.1.0"
    debug: bool = False

    # --- 运行形态（方案 2.4 分级降级矩阵 L1/L2/L3） ---
    # search_mode=AUTO 时按实际探测结果推导；显式指定则按指定值，探测失败自动降级并写 messages
    search_mode: SearchMode = "AUTO"
    storage_mode: StorageMode = "LOCAL"
    queue_mode: QueueMode = "SYNC"
    internet_enabled: bool = False
    local_storage_dir: str = "data/objects"

    # 单机同源部署：由 API 进程直接托管前端产物（`apps/dist`），
    # 这样 8000 一个端口就能同时提供页面与接口，不装 Caddy 也能跑；
    # 需要 HTTPS / 压缩 / 多站点时再上 Caddy（deploy/Caddyfile）。
    serve_static: bool = False
    static_root: str = "../apps/dist"

    # 能力探测（方案 2.4）：轻量 TCP 探测 + TTL 缓存，避免每次请求都探
    capability_cache_ttl_seconds: float = 30.0
    probe_timeout_seconds: float = 0.4

    # --- 知识入库（I2） ---
    # 切片尺寸：中文约 1.5 字/token，1000 字 ≈ 660 token，落在 512~1024 区间
    chunk_max_chars: int = 1000
    chunk_min_chars: int = 200
    max_upload_mb: int = 50

    # --- 数据库（P0-6 落地） ---
    database_url: str = "postgresql+psycopg://kb:kb@127.0.0.1:5432/kb"
    db_pool_size: int = 5

    # --- 缓存 / 队列（Garnet 或 Memurai，Redis 协议） ---
    redis_url: str = "redis://127.0.0.1:6379/0"

    # --- 对象存储（MinIO / S3 兼容，P0-2 落地） ---
    s3_endpoint: str = "http://127.0.0.1:9000"
    s3_access_key: str = Field(default="", repr=False)
    s3_secret_key: str = Field(default="", repr=False)
    s3_region: str = "us-east-1"  # MinIO 接受任意值；AWS 需与桶所在区域一致
    s3_bucket_raw: str = "raw"
    s3_bucket_thumb: str = "thumb"
    s3_bucket_export: str = "export"

    # --- 本地推理服务（P0-10 落地；替代 TEI） ---
    embed_base_url: str = "http://127.0.0.1:8001"
    rerank_base_url: str = "http://127.0.0.1:8002"
    ocr_base_url: str = "http://127.0.0.1:8003"

    # --- 生成侧：单位统一 API / 开发期 DeepSeek ---
    llm_base_url: str = "https://api.deepseek.com/v1"
    llm_api_key: str = Field(default="", repr=False)
    llm_model_chat: str = "deepseek-chat"
    llm_supports_vision: bool = False

    # --- 视觉兜底开关（方案 3.4） ---
    vision_fallback_mode: VisionFallbackMode = "off"

    # --- 认证（I1-3） ---
    # ⚠️ 生产必须改：JWT 密钥泄露等于所有账号被冒用
    jwt_secret: str = Field(default="dev-only-change-me-in-env", repr=False)
    jwt_algorithm: Literal["HS256"] = "HS256"
    token_issuer: str = "fault-kb"
    access_token_ttl_minutes: int = 480  # 一个班次 8 小时
    # 演示账号初始密码（仅 seed 用；生产环境不要设这个变量）
    seed_password: str = Field(default="Kb@123456", repr=False)


settings = Settings()
