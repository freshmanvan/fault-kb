"""案例域：故障案例、有序步骤、不可变版本（方案 4.2 / 5.6）。

`fault_case` 存"当前版本指针"，每次修订追加 `case_version` 快照；
历史回答引用的版本永不改写（方案 4.4 规则 1）。
"""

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
    Numeric,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, PkMixin, SoftDeleteMixin, TimestampMixin

CASE_STATUS = "'DRAFT','PENDING_REVIEW','PUBLISHED','REJECTED','ARCHIVED'"
RISK_LEVELS = "'S1','S2','S3'"


class FaultCase(Base, PkMixin, TimestampMixin, SoftDeleteMixin):
    """结构化故障案例（前端 `FaultCase`）。"""

    __tablename__ = "fault_case"
    __table_args__ = (
        CheckConstraint(f"status IN ({CASE_STATUS})", name="status"),
        CheckConstraint(
            "severity IS NULL OR severity IN ('low','medium','high','critical')", name="severity"
        ),
        Index("uq_fault_case_case_no", "case_no", unique=True),
        Index("ix_fault_case_status", "status", "fault_type"),
        Index("ix_fault_case_signature", "signature"),
        Index("ix_fault_case_fault_type", "fault_type"),
    )

    case_no: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    fault_type: Mapped[str] = mapped_column(String(64), nullable=False)
    fault_name: Mapped[str | None] = mapped_column(String(128))
    error_codes: Mapped[list[str]] = mapped_column(
        ARRAY(String(64)), nullable=False, server_default=text("'{}'::varchar[]")
    )
    device_models: Mapped[list[str]] = mapped_column(
        ARRAY(String(128)), nullable=False, server_default=text("'{}'::varchar[]")
    )
    processes: Mapped[list[str]] = mapped_column(
        ARRAY(String(128)), nullable=False, server_default=text("'{}'::varchar[]")
    )
    symptoms: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default=text("'{}'::text[]")
    )
    causes: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default=text("'{}'::text[]")
    )
    resolution_result: Mapped[str | None] = mapped_column(Text)
    severity: Mapped[str | None] = mapped_column(String(16))
    safety_notes: Mapped[str | None] = mapped_column(Text)
    applicability: Mapped[dict] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    source_document_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("document.id")
    )
    source_locator: Mapped[str | None] = mapped_column(String(255))
    source: Mapped[str] = mapped_column(String(24), nullable=False, default="admin_created")
    signature: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="DRAFT")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    current_version_id: Mapped[int | None] = mapped_column(BigInteger)
    data_class: Mapped[str] = mapped_column(String(16), nullable=False, default="internal")
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("sys_user.id"))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CaseStep(Base, PkMixin):
    """有序处置步骤（前端 `CaseStep`：sequence / action / expected / risk_level）。"""

    __tablename__ = "case_step"
    __table_args__ = (
        CheckConstraint(f"risk_level IN ({RISK_LEVELS})", name="risk_level"),
        Index("ix_case_step_case_id", "case_id", "sequence"),
    )

    case_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("fault_case.id", ondelete="CASCADE"), nullable=False
    )
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    action: Mapped[str] = mapped_column(Text, nullable=False)
    expected: Mapped[str | None] = mapped_column(Text)
    risk_level: Mapped[str] = mapped_column(String(4), nullable=False, default="S1")
    cause_index: Mapped[int | None] = mapped_column(Integer)


class CaseVersion(Base, PkMixin):
    """案例不可变版本快照（append-only）。"""

    __tablename__ = "case_version"
    __table_args__ = (
        Index("uq_case_version_case_id_version", "case_id", "version", unique=True),
    )

    case_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("fault_case.id", ondelete="CASCADE"), nullable=False
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False)
    change_note: Mapped[str | None] = mapped_column(Text)
    editor_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("sys_user.id"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    weight_score: Mapped[float | None] = mapped_column(Numeric(4, 3))
