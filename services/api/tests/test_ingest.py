"""I2-1/I2-2 测试：Word 解析与切片（不需要数据库）。"""

from __future__ import annotations

import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest
from app.ingest import IngestError, chunk_document, parse_docx
from app.ingest.chunker import CHUNK_MERGED, CHUNK_TABLE, TABLE_PREFIX, chunk_summary
from app.ingest.docx_parser import KIND_HEADING, KIND_IMAGE, KIND_PARAGRAPH, KIND_TABLE
from app.ingest.docx_writer import build_docx, build_docx_from_blocks

WORK_DIR = Path(__file__).parent / "_ingest_tmp"


@pytest.fixture()
def workdir() -> Iterator[Path]:
    shutil.rmtree(WORK_DIR, ignore_errors=True)
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    yield WORK_DIR
    shutil.rmtree(WORK_DIR, ignore_errors=True)


# ------------------------------------------------------------------ 解析


def test_parse_headings_and_paragraphs_in_order(workdir: Path) -> None:
    path = build_docx_from_blocks(
        workdir / "manual.docx",
        [
            ("heading", (1, "通信故障处理手册")),
            ("paragraph", "本手册适用于现场通信中断类故障。"),
            ("heading", (2, "2.1 网口灯不亮")),
            ("paragraph", "先检查网线是否插紧。"),
            ("paragraph", "再确认交换机端口是否 up。"),
        ],
        title="通信故障处理手册",
    )
    doc = parse_docx(path)

    assert doc.title == "通信故障处理手册"
    kinds = [block.kind for block in doc.blocks]
    assert kinds == [KIND_HEADING, KIND_PARAGRAPH, KIND_HEADING, KIND_PARAGRAPH, KIND_PARAGRAPH]
    assert [block.level for block in doc.blocks if block.kind == KIND_HEADING] == [1, 2]
    assert doc.blocks[3].text == "先检查网线是否插紧。"
    assert doc.heading_count == 2
    assert doc.author == "kb-sample"


def test_parse_table_rendered_as_pipe_rows(workdir: Path) -> None:
    path = build_docx_from_blocks(
        workdir / "table.docx",
        [
            ("heading", (1, "故障速查")),
            (
                "table",
                [
                    ["现象", "原因", "处置"],
                    ["网口灯不亮", "网线松动", "重新插拔并确认指示灯"],
                ],
            ),
        ],
    )
    doc = parse_docx(path)
    table = next(block for block in doc.blocks if block.kind == KIND_TABLE)
    assert "现象 | 原因 | 处置" in table.text
    assert "网口灯不亮 | 网线松动 | 重新插拔并确认指示灯" in table.text


def test_parse_image_caption_kept(workdir: Path) -> None:
    path = build_docx_from_blocks(
        workdir / "img.docx",
        [("heading", (1, "接线示意")), ("image", "图1 通信模块接线顺序"), ("paragraph", "见图1。")],
    )
    doc = parse_docx(path)
    image = next(block for block in doc.blocks if block.kind == KIND_IMAGE)
    assert image.text == "图1 通信模块接线顺序"


def test_parse_rejects_wrong_extension(workdir: Path) -> None:
    path = workdir / "old.doc"
    path.write_bytes(b"not a docx")
    with pytest.raises(IngestError, match="不是 Word 2007"):
        parse_docx(path)


def test_parse_rejects_corrupt_zip(workdir: Path) -> None:
    path = workdir / "broken.docx"
    path.write_bytes(b"PK\x03\x04 definitely-not-a-zip")
    with pytest.raises(IngestError, match="文件损坏"):
        parse_docx(path)


def test_parse_missing_file(workdir: Path) -> None:
    with pytest.raises(IngestError, match="文件不存在"):
        parse_docx(workdir / "nope.docx")


# ------------------------------------------------------------------ 切片


def test_chunk_never_splits_section(workdir: Path) -> None:
    path = build_docx_from_blocks(
        workdir / "two-sections.docx",
        [
            ("heading", (1, "1 现象")),
            ("paragraph", "现场反馈通信中断。" + "现象描述。" * 60),
            ("heading", (1, "2 处置")),
            ("paragraph", "重启通信模块。" + "处置动作。" * 60),
        ],
    )
    chunks = chunk_document(parse_docx(path))
    assert len(chunks) >= 2
    for chunk in chunks:
        if "1 现象" in chunk.section_path:
            assert "处置动作" not in chunk.content, "章节内容被切串了"
        if "2 处置" in chunk.section_path:
            assert "现象描述" not in chunk.content, "章节内容被切串了"


def test_chunk_respects_max_chars(workdir: Path) -> None:
    path = build_docx_from_blocks(
        workdir / "long.docx",
        [("heading", (1, "长篇")), ("paragraph", "这是一句用于测试切片长度的话。" * 8)],
    )
    chunks = chunk_document(parse_docx(path), max_chars=600, min_chars=150)
    assert chunks, "长文档必须切出至少一块"
    summary = chunk_summary(chunks)
    assert summary["max_len"] <= 600, f"超上限：{summary['max_len']}"


def test_chunk_has_locator_and_section_path(workdir: Path) -> None:
    path = build_docx_from_blocks(
        workdir / "nested.docx",
        [
            ("heading", (1, "3 故障处置")),
            ("heading", (2, "3.2 通信类故障")),
            ("paragraph", "检查网线与交换机端口。" * 12),
        ],
    )
    chunks = chunk_document(parse_docx(path))
    assert chunks
    chunk = chunks[0]
    assert "3 故障处置 > 3.2 通信类故障" in chunk.section_path
    assert chunk.source_locator.startswith(f"{chunk.section_path}/para")
    assert chunk.section_title == chunk.section_path.rsplit(" > ", 1)[-1]


def test_chunk_table_marked_and_prefixed(workdir: Path) -> None:
    path = build_docx_from_blocks(
        workdir / "tbl.docx",
        [("heading", (1, "速查")), ("table", [["现象", "处置"], ["灯不亮", "换网线"]])],
    )
    chunks = chunk_document(parse_docx(path))
    table_chunks = [chunk for chunk in chunks if chunk.chunk_type == CHUNK_TABLE]
    assert table_chunks, "表格必须单独成块，否则三列对应关系会被切散"
    assert table_chunks[0].content.startswith(TABLE_PREFIX)


def test_short_sibling_sections_are_merged(workdir: Path) -> None:
    """短小节合并：否则每篇 5000 文档会碎成几万个"一句话"块，召回质量崩掉。"""
    path = build_docx_from_blocks(
        workdir / "short-sections.docx",
        [
            ("heading", (1, "2 故障现象")),
            ("heading", (2, "2.1 灯不亮")),
            ("paragraph", "LINK 灯不亮。"),
            ("heading", (2, "2.2 数据不上送")),
            ("paragraph", "ACT 灯不闪。"),
        ],
    )
    chunks = chunk_document(parse_docx(path))
    assert len(chunks) == 1, f"两个短小节应合并成一块，实际 {len(chunks)} 块"
    merged = chunks[0]
    assert merged.chunk_type == CHUNK_MERGED
    # 第一小节的归属由 section_path/locator 表达，被并进来的小节标题内联进正文
    assert "2.1 灯不亮" in merged.section_path
    assert "2.2 数据不上送" in merged.content
    assert merged.content.count("：") >= 1


def test_chunk_document_without_headings_uses_title(workdir: Path) -> None:
    path = build_docx(workdir / "plain.docx", title="纯段落文档", paragraphs=["没有标题的正文。"])
    chunks = chunk_document(parse_docx(path))
    assert chunks
    assert chunks[0].section_path == "纯段落文档"


def test_chunk_empty_document_returns_empty(workdir: Path) -> None:
    path = build_docx(workdir / "empty.docx", title="空文档")
    assert chunk_document(parse_docx(path)) == []
