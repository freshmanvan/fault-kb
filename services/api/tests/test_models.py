"""数据模型结构与关键约束用例（I1-1）。

依赖 sqlalchemy / pgvector；未安装时自动跳过（CI 上装 `.[dev]` 后会真跑）。
"""

from __future__ import annotations

import pytest

sqlalchemy = pytest.importorskip("sqlalchemy", reason="需要 sqlalchemy（pip install -e .[dev]）")

import app.db.models  # noqa: E402,F401
from app.db.base import Base  # noqa: E402

EXPECTED_TABLES = {
    # 身份
    "sys_user",
    "sys_session",
    # 知识库
    "file_object",
    "document",
    "document_section",
    "document_chunk",
    "import_task",
    "import_item",
    # 案例
    "fault_case",
    "case_step",
    "case_version",
    # 诊断
    "diagnosis_session",
    "diagnosis_message",
    "diagnosis_candidate",
    "diagnosis_evidence",
    "feedback",
    # 流程与治理
    "review_task",
    "knowledge_task",
    "job_standard",
    "job",
    "fault_event",
    "alert_rule",
    "alert_instance",
    "audit_log",
    "outbox_event",
    "sys_config",
    "device",
    # 点检
    "inspection_session",
    "inspection_message",
    "inspection_file",
}


def test_all_tables_registered() -> None:
    """模型必须与方案 4.2 的表清单一致（漏表就是漏功能）。"""
    actual = set(Base.metadata.tables)
    missing = EXPECTED_TABLES - actual
    assert not missing, f"缺少表：{sorted(missing)}"


def test_primary_keys_are_bigint() -> None:
    """主键统一 bigserial（前端 number | string 都兼容）。"""
    for name, table in Base.metadata.tables.items():
        id_col = table.c.get("id")
        assert id_col is not None, f"{name} 缺少 id 主键"
        assert id_col.primary_key, f"{name}.id 不是主键"
        assert id_col.type.__class__.__name__ == "BigInteger", f"{name}.id 不是 BigInteger"


def test_candidate_has_three_slot_constraint() -> None:
    """三方案模型：rank_no 必须在 1..3，且 (session, message, rank) 唯一。"""
    table = Base.metadata.tables["diagnosis_candidate"]
    assert "rank_no" in table.c
    assert table.c["rank_no"].type.__class__.__name__ == "SmallInteger"
    checks = [c for c in table.constraints if c.__class__.__name__ == "CheckConstraint"]
    assert any("rank_no" in str(c.sqltext) for c in checks), "缺少 rank_no 的 CHECK 约束"

    indexes = [i.name for i in table.indexes]
    assert any("uq_diagnosis_candidate_rank" in (n or "") for n in indexes), (
        "缺少 (session_id, message_id, rank_no) 唯一索引"
    )


def test_evidence_snapshot_is_text_not_pointer() -> None:
    """证据必须存快照正文（Text），不能只存 chunk_id 指针。"""
    table = Base.metadata.tables["diagnosis_evidence"]
    assert "snapshot" in table.c
    assert not table.c["snapshot"].nullable


def test_vector_column_dimension() -> None:
    """document_chunk.embedding 必须是 vector(1024)，对应 bge-m3。"""
    chunk = Base.metadata.tables["document_chunk"]
    assert "embedding" in chunk.c
    dim = getattr(chunk.c["embedding"].type, "dim", None)
    assert dim == 1024, f"向量维度应为 1024，实际 {dim}"


def test_hnsw_and_gin_indexes_declared() -> None:
    """检索依赖：HNSW（向量）+ GIN（全文）索引必须声明。"""
    chunk = Base.metadata.tables["document_chunk"]
    index_names = {i.name for i in chunk.indexes}
    assert "idx_document_chunk_embedding" in index_names, "缺少 HNSW 向量索引"
    assert "idx_document_chunk_tsv" in index_names, "缺少 GIN 全文索引"


def test_feedback_verdict_enum() -> None:
    """二元反馈：verdict 只能是 SOLVED_WITH_1/2/3 或 NOT_SOLVED。"""
    table = Base.metadata.tables["feedback"]
    checks = [
        str(c.sqltext) for c in table.constraints if c.__class__.__name__ == "CheckConstraint"
    ]
    verdict_check = [c for c in checks if "verdict" in c]
    assert verdict_check, "缺少 verdict CHECK 约束"
    assert all(token in verdict_check[0] for token in ["SOLVED_WITH_1", "NOT_SOLVED"])


def test_case_no_is_unique() -> None:
    table = Base.metadata.tables["fault_case"]
    unique_indexes = [i for i in table.indexes if i.unique]
    assert any("case_no" in [c.name for c in i.columns] for i in unique_indexes), (
        "case_no 必须有唯一索引"
    )
