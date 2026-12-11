"""audit_log append-only 约束（I1-5）。

方案 11 要求审计"不可改、不可删"。仅靠应用层自觉不够——一条 psql 就能改历史。
这里在数据库层加触发器：任何 UPDATE / DELETE / TRUNCATE 直接报错。

理由与代价：
- 好处：审计可信，满足事后追责与合规检查；
- 代价：**写错了也改不了**，所以 `app/core/audit.py` 只留一个写入入口，
  且动作名必须先在 `AUDIT_ACTIONS` 登记；
- 清理历史只能靠归档（导出后整表重建），不提供在线删改。

Revision ID: 0002_audit_append_only
Revises: 0001_initial_schema
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0002_audit_append_only"
down_revision: str | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_FUNC = """
CREATE OR REPLACE FUNCTION kb_audit_log_append_only() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'audit_log 是 append-only 表：禁止 % 操作（方案 11）', TG_OP
        USING ERRCODE = 'insufficient_privilege';
END;
$$ LANGUAGE plpgsql;
"""

_TRIGGER = """
DROP TRIGGER IF EXISTS trg_audit_log_append_only ON audit_log;
CREATE TRIGGER trg_audit_log_append_only
    BEFORE UPDATE OR DELETE ON audit_log
    FOR EACH ROW EXECUTE FUNCTION kb_audit_log_append_only();
"""

_TRUNCATE_TRIGGER = """
DROP TRIGGER IF EXISTS trg_audit_log_no_truncate ON audit_log;
CREATE TRIGGER trg_audit_log_no_truncate
    BEFORE TRUNCATE ON audit_log
    FOR EACH STATEMENT EXECUTE FUNCTION kb_audit_log_append_only();
"""


def upgrade() -> None:
    op.execute(_FUNC)
    op.execute(_TRIGGER)
    op.execute(_TRUNCATE_TRIGGER)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_audit_log_no_truncate ON audit_log;")
    op.execute("DROP TRIGGER IF EXISTS trg_audit_log_append_only ON audit_log;")
    op.execute("DROP FUNCTION IF EXISTS kb_audit_log_append_only();")
