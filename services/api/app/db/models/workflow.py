"""流程与治理域：审核任务、知识任务、岗位标准、任务队列、事件与预警、审计（方案 4.2 / 7）。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, PkMixin, SoftDeleteMixin, TimestampMixin

REVIEW_TARGETS = "'CASE','SESSION_ASSIST','KNOWLEDGE'"
KNOWLEDGE_TASKS = "'IMPORT_REVIEW','MATERIAL_SUPPLEMENT','JOB_STANDARD_REVIEW'"
JOB_STATUS = "'PENDING','RUNNING','DONE','FAILED','DEAD'"


class ReviewTask(Base, PkMixin, TimestampMixin):
    """审核/辅助任务（前端 `ReviewTask`）。未解决会话 → SESSION_ASSIST。"""

    __tablename__ = "review_task"
    __table_args__ = (
        CheckConstraint(f"target_type IN ({REVIEW_TARGETS})", name="target_type"),
        CheckConstraint(
            "status IN ('PENDING','IN_REVIEW','APPROVED','REJECTED','CLOSED')", name="status"
        ),
        Index("ix_review_task_target", "target_type", "target_id"),
        Index("ix_review_task_status", "status", "created_at"),
    )

    target_type: Mapped[str] = mapped_column(String(24), nullable=False)
    target_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    session_id: Mapped[int | None] = mapped_column(BigInteger)
    feedback_id: Mapped[int | None] = mapped_column(BigInteger)
    candidate_case_id: Mapped[int | None] = mapped_column(BigInteger)
    submitter_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("sys_user.id"))
    reviewer_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("sys_user.id"))
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="PENDING")
    decision: Mapped[str | None] = mapped_column(String(16))
    comments: Mapped[str | None] = mapped_column(Text)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    snapshot: Mapped[dict] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )


class KnowledgeTask(Base, PkMixin, TimestampMixin):
    """知识任务（前端 `KnowledgeTask`）：导入审核 / 资料补充 / 岗位标准审核。"""

    __tablename__ = "knowledge_task"
    __table_args__ = (
        CheckConstraint(f"task_type IN ({KNOWLEDGE_TASKS})", name="task_type"),
        CheckConstraint("status IN ('PENDING','APPROVED','REJECTED')", name="status"),
        Index("ix_knowledge_task_status", "status", "created_at"),
    )

    task_type: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="PENDING")
    document_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("document.id"))
    case_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("fault_case.id"))
    feedback_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("feedback.id"))
    job_standard_id: Mapped[int | None] = mapped_column(BigInteger)
    problem_detail: Mapped[str | None] = mapped_column(Text)
    solution: Mapped[str | None] = mapped_column(Text)
    comments: Mapped[str | None] = mapped_column(Text)
    decided_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("sys_user.id"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class JobStandard(Base, PkMixin, TimestampMixin, SoftDeleteMixin):
    """岗位标准化资料（前端 `JobStandard`）。"""

    __tablename__ = "job_standard"
    __table_args__ = (CheckConstraint("status IN ('PENDING','ACTIVE','ARCHIVED')", name="status"),)

    title: Mapped[str] = mapped_column(String(255), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str | None] = mapped_column(String(128))
    size: Mapped[int | None] = mapped_column(BigInteger)
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False)
    file_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("file_object.id"))
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="ACTIVE")
    uploaded_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("sys_user.id"))


class Job(Base, PkMixin):
    """PostgreSQL 任务队列（方案 3: SKIP LOCKED，替代 Celery + Redis）。"""

    __tablename__ = "job"
    __table_args__ = (
        CheckConstraint(f"status IN ({JOB_STATUS})", name="status"),
        Index(
            "ix_job_claim",
            "priority",
            "run_after",
            postgresql_where=text("status = 'PENDING'"),
        ),
        Index("ix_job_status", "status"),
    )

    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    payload: Mapped[dict] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="PENDING")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    run_after: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    locked_by: Mapped[str | None] = mapped_column(String(64))
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class FaultEvent(Base, PkMixin):
    """统一故障事件事实表（统计与预警的唯一口径，方案 7.4）。"""

    __tablename__ = "fault_event"
    __table_args__ = (
        Index("uq_fault_event_event_no", "event_no", unique=True),
        Index("ix_fault_event_device", "device_code", "fault_type", "occurred_at"),
        Index("ix_fault_event_occurred_at", "occurred_at"),
    )

    event_no: Mapped[str] = mapped_column(String(32), nullable=False)
    session_id: Mapped[int | None] = mapped_column(BigInteger)
    device_code: Mapped[str | None] = mapped_column(String(64))
    device_model: Mapped[str | None] = mapped_column(String(128))
    process_name: Mapped[str | None] = mapped_column(String(128))
    fault_type: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="OPEN")
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    session_ids: Mapped[dict] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )


class AlertRule(Base, PkMixin):
    """预警规则（重复故障 / 久修未决 / 环比异常）。"""

    __tablename__ = "alert_rule"
    __table_args__ = (CheckConstraint("status IN ('ACTIVE','DISABLED')", name="status"),)

    name: Mapped[str] = mapped_column(String(128), nullable=False)
    rule_type: Mapped[str] = mapped_column(String(32), nullable=False)
    window_hours: Mapped[int] = mapped_column(Integer, nullable=False, default=168)
    threshold: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    rule_json: Mapped[dict] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="ACTIVE")


class AlertInstance(Base, PkMixin):
    """预警实例（前端 `AlertItem`）：可确认、可关闭、去重。"""

    __tablename__ = "alert_instance"
    __table_args__ = (
        CheckConstraint("status IN ('OPEN','ACKNOWLEDGED','CLOSED')", name="status"),
        Index("uq_alert_instance_dedup", "rule_id", "device_code", "window_key", unique=True),
        Index("ix_alert_instance_status", "status", "created_at"),
    )

    rule_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("alert_rule.id"))
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    message: Mapped[str | None] = mapped_column(Text)
    level: Mapped[str] = mapped_column(String(16), nullable=False, default="WARNING")
    device_code: Mapped[str | None] = mapped_column(String(64))
    fault_event_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("fault_event.id"))
    window_key: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="OPEN")
    owner_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("sys_user.id"))
    evidence: Mapped[dict] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class AuditLog(Base, PkMixin):
    """审计（append-only，不可改不可删；方案 11）。"""

    __tablename__ = "audit_log"
    __table_args__ = (
        Index("ix_audit_log_target", "target_type", "target_id", "created_at"),
        Index("ix_audit_log_actor", "actor_id", "created_at"),
    )

    actor_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("sys_user.id"))
    actor_role: Mapped[str | None] = mapped_column(String(16))
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    target_type: Mapped[str | None] = mapped_column(String(24))
    target_id: Mapped[int | None] = mapped_column(BigInteger)
    before: Mapped[dict | None] = mapped_column(JSONB)
    after: Mapped[dict | None] = mapped_column(JSONB)
    ip: Mapped[str | None] = mapped_column(String(64))
    ua: Mapped[str | None] = mapped_column(String(255))
    trace_id: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class OutboxEvent(Base, PkMixin):
    """业务库 → 检索索引（OpenSearch）的可靠异步同步（L3 形态才启用）。"""

    __tablename__ = "outbox_event"
    __table_args__ = (
        Index("ix_outbox_event_published_at", "published_at"),
        Index("ix_outbox_event_aggregate", "aggregate_type", "aggregate_id"),
    )

    aggregate_type: Mapped[str] = mapped_column(String(32), nullable=False)
    aggregate_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    payload: Mapped[dict] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SysConfig(Base, PkMixin):
    """配置中心（阈值 / 开关 / 能力探测结果），支持热改。"""

    __tablename__ = "sys_config"
    __table_args__ = (Index("uq_sys_config_key", "key", unique=True),)

    key: Mapped[str] = mapped_column(String(128), nullable=False)
    value: Mapped[dict] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    description: Mapped[str | None] = mapped_column(Text)
    updated_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("sys_user.id"))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class Device(Base, PkMixin, TimestampMixin, SoftDeleteMixin):
    """设备主数据（可选：无接口时由人工维护字典）。"""

    __tablename__ = "device"
    __table_args__ = (Index("uq_device_device_code", "device_code", unique=True),)

    device_code: Mapped[str] = mapped_column(String(64), nullable=False)
    model: Mapped[str | None] = mapped_column(String(128))
    category: Mapped[str | None] = mapped_column(String(64))
    hw_version: Mapped[str | None] = mapped_column(String(64))
    org_id: Mapped[str | None] = mapped_column(String(64))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
