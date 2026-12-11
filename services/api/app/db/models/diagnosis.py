"""诊断域：会话、消息、三候选、证据快照、反馈（方案 4.2 / 6 / 7）。

三方案模型的落地表：
- `diagnosis_candidate`：一次回答最多 3 条并列方案（rank_no 1..3）；
- `diagnosis_evidence`：当时召回片段的**冻结快照**（存原文与分数，不存指针）；
- `feedback`：二元反馈（verdict = SOLVED_WITH_n / NOT_SOLVED）。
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
    SmallInteger,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, PkMixin, SoftDeleteMixin, TimestampMixin

SESSION_STATUS = "'CREATED','QUEUED','RUNNING','PROCESSING','ANALYZING','COMPLETED','FAILED'"
STRATEGIES = "'TOP_CASE','ALT_CAUSE','FALLBACK'"
CONFIDENCE = "'HIGH','MEDIUM','LOW'"
VERDICTS = "'SOLVED_WITH_1','SOLVED_WITH_2','SOLVED_WITH_3','NOT_SOLVED'"


class DiagnosisSession(Base, PkMixin, TimestampMixin, SoftDeleteMixin):
    """一次诊断会话（前端 `DiagnosisSession`）。"""

    __tablename__ = "diagnosis_session"
    __table_args__ = (
        CheckConstraint(f"status IN ({SESSION_STATUS})", name="status"),
        Index("ix_diagnosis_session_user_id", "user_id", "created_at"),
        Index("ix_diagnosis_session_status", "status"),
    )

    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("sys_user.id"), nullable=False)
    input_text: Mapped[str] = mapped_column(Text, nullable=False)
    device_code: Mapped[str | None] = mapped_column(String(64))
    device_model: Mapped[str | None] = mapped_column(String(128))
    process_name: Mapped[str | None] = mapped_column(String(128))
    software_version: Mapped[str | None] = mapped_column(String(64))
    attachment_ids: Mapped[list[int]] = mapped_column(
        ARRAY(BigInteger), nullable=False, server_default=text("'{}'::bigint[]")
    )
    title: Mapped[str | None] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="CREATED")
    answer_type: Mapped[str | None] = mapped_column(String(24))
    search_mode: Mapped[str | None] = mapped_column(String(16))
    capability_message: Mapped[str | None] = mapped_column(Text)
    clarification: Mapped[dict | None] = mapped_column(JSONB)
    safety_notice: Mapped[str | None] = mapped_column(Text)
    fault_event_id: Mapped[int | None] = mapped_column(BigInteger)
    error: Mapped[str | None] = mapped_column(Text)
    trace_id: Mapped[str | None] = mapped_column(String(64))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DiagnosisMessage(Base, PkMixin):
    """会话消息（前端 `DiagnosisMessage`：turn_no / role / status / result）。"""

    __tablename__ = "diagnosis_message"
    __table_args__ = (
        CheckConstraint("role IN ('USER','ASSISTANT')", name="role"),
        Index("uq_diagnosis_message_session_turn", "session_id", "turn_no", "role", unique=True),
    )

    session_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("diagnosis_session.id", ondelete="CASCADE"), nullable=False
    )
    turn_no: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    content: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="COMPLETED")
    error: Mapped[str | None] = mapped_column(Text)
    author_role: Mapped[str | None] = mapped_column(String(16))  # ADMIN：管理员辅助答复
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class DiagnosisCandidate(Base, PkMixin):
    """三候选方案（rank_no 1..3；strategy 决定证据分组）。"""

    __tablename__ = "diagnosis_candidate"
    __table_args__ = (
        CheckConstraint("rank_no BETWEEN 1 AND 3", name="rank_no"),
        CheckConstraint(f"strategy IN ({STRATEGIES})", name="strategy"),
        CheckConstraint(f"confidence IN ({CONFIDENCE})", name="confidence"),
        Index("uq_diagnosis_candidate_rank", "session_id", "message_id", "rank_no", unique=True),
    )

    session_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("diagnosis_session.id", ondelete="CASCADE"), nullable=False
    )
    message_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("diagnosis_message.id", ondelete="CASCADE")
    )
    rank_no: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    strategy: Mapped[str] = mapped_column(String(16), nullable=False)
    fault_type: Mapped[str | None] = mapped_column(String(64))
    fault_name: Mapped[str | None] = mapped_column(String(128))
    confidence: Mapped[str] = mapped_column(String(8), nullable=False, default="MEDIUM")
    steps: Mapped[list] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    citations: Mapped[list] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    payload: Mapped[dict] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    case_ids: Mapped[list[int]] = mapped_column(
        ARRAY(BigInteger), nullable=False, server_default=text("'{}'::bigint[]")
    )
    is_grounded: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    grounded_note: Mapped[str | None] = mapped_column(Text)
    score: Mapped[float | None] = mapped_column(Numeric(6, 4))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class DiagnosisEvidence(Base, PkMixin):
    """证据冻结快照（方案 4.4 规则 2：存原文与分数，不存 chunk 指针）。"""

    __tablename__ = "diagnosis_evidence"
    __table_args__ = (Index("ix_diagnosis_evidence_session_id", "session_id", "rank"),)

    session_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("diagnosis_session.id", ondelete="CASCADE"), nullable=False
    )
    candidate_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("diagnosis_candidate.id", ondelete="CASCADE")
    )
    message_id: Mapped[int | None] = mapped_column(BigInteger)
    chunk_id: Mapped[int | None] = mapped_column(BigInteger)
    document_id: Mapped[int | None] = mapped_column(BigInteger)
    rank: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    source_type: Mapped[str | None] = mapped_column(String(16))
    ref_no: Mapped[str | None] = mapped_column(String(64))
    source_locator: Mapped[str | None] = mapped_column(String(255))
    snapshot: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str | None] = mapped_column(String(64))
    scores: Mapped[dict] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    is_selected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    snapshot_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Feedback(Base, PkMixin):
    """处理反馈：二元判定 + 现场补充信息。"""

    __tablename__ = "feedback"
    __table_args__ = (
        CheckConstraint("status IN ('RESOLVED','PARTIAL','UNRESOLVED')", name="status"),
        CheckConstraint(f"verdict IS NULL OR verdict IN ({VERDICTS})", name="verdict"),
        CheckConstraint(
            "issue_type IS NULL OR issue_type IN ('TEST','MATERIAL_OTHER')", name="issue_type"
        ),
        Index("ix_feedback_session_id", "session_id"),
    )

    session_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("diagnosis_session.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("sys_user.id"))
    verdict: Mapped[str | None] = mapped_column(String(24))
    selected_candidate: Mapped[int | None] = mapped_column(SmallInteger)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="RESOLVED")
    issue_type: Mapped[str | None] = mapped_column(String(24))
    search_resolved: Mapped[bool | None] = mapped_column(Boolean)
    problem_detail: Mapped[str | None] = mapped_column(Text)
    solution: Mapped[str | None] = mapped_column(Text)
    actual_cause: Mapped[str | None] = mapped_column(Text)
    actual_steps: Mapped[str | None] = mapped_column(Text)
    duration_minutes: Mapped[int | None] = mapped_column(Integer)
    attachment_ids: Mapped[list[int]] = mapped_column(
        ARRAY(BigInteger), nullable=False, server_default=text("'{}'::bigint[]")
    )
    used_case_ids: Mapped[list[int]] = mapped_column(
        ARRAY(BigInteger), nullable=False, server_default=text("'{}'::bigint[]")
    )
    high_risk_executed: Mapped[bool | None] = mapped_column(Boolean)
    technical_confirmer: Mapped[str | None] = mapped_column(String(64))
    submit_for_review: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
