"""智能点检域（前端 `InspectionSession` / `InspectionMessage` / `InspectionFileRecord`）。

点检与诊断的区别：点检是"按清单逐项确认"，可以多轮追加消息，但**不是诊断循环**。
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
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


class InspectionSession(Base, PkMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "inspection_session"
    __table_args__ = (
        CheckConstraint(
            "status IN ('CREATED','QUEUED','RUNNING','COMPLETED','FAILED')", name="status"
        ),
        Index("ix_inspection_session_user_id", "user_id", "created_at"),
    )

    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("sys_user.id"), nullable=False)
    title: Mapped[str | None] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="CREATED")
    error: Mapped[str | None] = mapped_column(Text)


class InspectionMessage(Base, PkMixin):
    __tablename__ = "inspection_message"
    __table_args__ = (
        CheckConstraint("role IN ('USER','ASSISTANT')", name="role"),
        CheckConstraint(
            "status IN ('PENDING','QUEUED','RUNNING','COMPLETED','FAILED')", name="status"
        ),
        Index("ix_inspection_message_session_id", "session_id", "turn_no"),
    )

    session_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("inspection_session.id", ondelete="CASCADE"), nullable=False
    )
    turn_no: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    content: Mapped[str | None] = mapped_column(Text)
    result: Mapped[dict | None] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="COMPLETED")
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class InspectionFile(Base, PkMixin):
    __tablename__ = "inspection_file"
    __table_args__ = (Index("ix_inspection_file_session_id", "session_id"),)

    session_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("inspection_session.id", ondelete="CASCADE"), nullable=False
    )
    message_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("inspection_message.id", ondelete="CASCADE")
    )
    file_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("file_object.id"), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    size: Mapped[int | None] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    meta: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
