"""知识库域：文件、文档、章节、切片、批量导入（方案 4.2 / 5）。

三类知识库由 `library_type` 区分（TEST_CASE / PRODUCT / QUALITY），与前端 `LibraryType` 一致。
"""

from __future__ import annotations

from datetime import date, datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, PkMixin, SoftDeleteMixin, TimestampMixin

EMBED_DIM = 1024  # bge-m3

LIBRARY_TYPES = "'TEST_CASE','PRODUCT','QUALITY'"


class FileObject(Base, PkMixin, TimestampMixin, SoftDeleteMixin):
    """统一上传文件（截图 / 附件 / Word 原件）——前端 `FileRecord` 的来源。"""

    __tablename__ = "file_object"
    __table_args__ = (Index("uq_file_object_sha256", "sha256", unique=True),)

    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str | None] = mapped_column(String(128))
    size: Mapped[int | None] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False)
    uploader_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("sys_user.id"))
    purpose: Mapped[str] = mapped_column(String(32), nullable=False, default="attachment")


class Document(Base, PkMixin, TimestampMixin, SoftDeleteMixin):
    """知识文档（Word/PDF/手册）。"""

    __tablename__ = "document"
    __table_args__ = (
        CheckConstraint(f"library_type IN ({LIBRARY_TYPES})", name="library_type"),
        CheckConstraint(
            "status IN ('PENDING','PARSING','PARSED','FAILED','ARCHIVED')", name="status"
        ),
        Index("uq_document_sha256", "sha256", unique=True),
        Index("ix_document_library_type", "library_type", "status"),
    )

    library_type: Mapped[str] = mapped_column(String(16), nullable=False, default="TEST_CASE")
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str | None] = mapped_column(String(128))
    size: Mapped[int | None] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    file_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("file_object.id"))
    doc_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="PENDING")
    parse_error: Mapped[str | None] = mapped_column(Text)
    chunk_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    uploaded_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("sys_user.id"))
    data_class: Mapped[str] = mapped_column(String(16), nullable=False, default="internal")


class DocumentSection(Base, PkMixin):
    """文档章节树（前端 `KnowledgeSection`）。"""

    __tablename__ = "document_section"
    __table_args__ = (Index("ix_document_section_document_id", "document_id", "sequence"),)

    document_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("document.id", ondelete="CASCADE"), nullable=False
    )
    parent_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("document_section.id"))
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    level: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    content: Mapped[str | None] = mapped_column(Text)
    source_locator: Mapped[str | None] = mapped_column(String(255))


class DocumentChunk(Base, PkMixin):
    """检索最小单元（前端 `KnowledgeChunk`）：向量 + 全文 + 原文定位。"""

    __tablename__ = "document_chunk"
    __table_args__ = (
        Index(
            "idx_document_chunk_embedding",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
            postgresql_with={"m": 16, "ef_construction": 64},
            postgresql_where=text("is_active"),
        ),
        Index("idx_document_chunk_tsv", "tsv", postgresql_using="gin"),
        Index("ix_document_chunk_document_id", "document_id", "sequence"),
    )

    document_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("document.id", ondelete="CASCADE"), nullable=False
    )
    section_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("document_section.id"),
    )
    sequence: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    chunk_type: Mapped[str] = mapped_column(String(16), nullable=False, default="TEXT")
    content: Mapped[str] = mapped_column(Text, nullable=False)
    source_locator: Mapped[str] = mapped_column(String(255), nullable=False)
    heading_level: Mapped[int | None] = mapped_column(Integer)
    section_title: Mapped[str | None] = mapped_column(String(255))
    token_count: Mapped[int | None] = mapped_column(Integer)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBED_DIM))
    tsv: Mapped[str | None] = mapped_column(TSVECTOR)
    embed_model: Mapped[str | None] = mapped_column(String(64))
    embed_backend: Mapped[str | None] = mapped_column(String(16), default="gpu-fp16")
    embed_ver: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    meta: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ImportTask(Base, PkMixin, TimestampMixin):
    """Word 批量导入任务（前端 `ImportTask`）。"""

    __tablename__ = "import_task"
    __table_args__ = (
        CheckConstraint(f"library_type IN ({LIBRARY_TYPES})", name="library_type"),
        CheckConstraint(
            "status IN ('PENDING','QUEUED','RUNNING','PROCESSING','COMPLETED','FAILED')",
            name="status",
        ),
    )

    library_type: Mapped[str] = mapped_column(String(16), nullable=False, default="TEST_CASE")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="PENDING")
    total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    succeeded: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("sys_user.id"))
    error: Mapped[str | None] = mapped_column(Text)


class ImportItem(Base, PkMixin, TimestampMixin):
    """导入任务里的单个文件（前端 `ImportItem`）。"""

    __tablename__ = "import_item"
    __table_args__ = (Index("ix_import_item_task_id", "task_id", "status"),)

    task_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("import_task.id", ondelete="CASCADE"), nullable=False
    )
    file_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("file_object.id"))
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="PENDING")
    error: Mapped[str | None] = mapped_column(Text)
    document_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("document.id"))
    case_id: Mapped[int | None] = mapped_column(BigInteger)
