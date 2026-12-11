"""初始表结构（I1-1）：按方案 4.2 建立全部业务表。

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-10

实现方式说明（重要）：
本迁移用 `Base.metadata.create_all()` 建表，而不是逐张手写 DDL。
理由：
  1. **单一事实来源**：表结构只写在 `app/db/models/`，避免迁移脚本与模型漂移；
  2. 模型里已显式声明 CHECK / 唯一索引 / 部分索引 / HNSW / GIN，
     `create_all` 会原样建出，语义不丢；
  3. 30 张表的手写 DDL 极易漏字段，而漏字段的错误要等到业务层才炸。

代价与纪律：
  - 后续**增量变更必须是显式迁移**（`alembic revision -m` 手写），不能再向本迁移追加；
  - 若只改模型不改迁移，线上库不会变——因此每次改模型后必须
    `alembic revision --autogenerate` 生成对比迁移并 review。
"""

from __future__ import annotations

from collections.abc import Sequence

import app.db.models  # noqa: F401  —— 注册全部表
from alembic import op
from app.db.base import Base

revision: str = "0001_initial_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    # checkfirst=True：重复执行不报错（便于本地反复 reset）
    Base.metadata.create_all(bind=bind)


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
