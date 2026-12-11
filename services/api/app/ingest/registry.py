"""解析入口：按扩展名分派。

PDF 走可选依赖 PyMuPDF（`pip install pymupdf`），缺依赖时**明确报错**，
不返回空正文 —— 空正文入库比报错危险得多：文档看着"成功"，实际搜不到。
"""

from __future__ import annotations

from pathlib import Path

from .docx_parser import ParsedDocument, parse_docx
from .errors import IngestError

SUPPORTED_SUFFIXES = (".docx", ".docm")
PDF_SUFFIXES = (".pdf",)


def parse_pdf(path: str | Path) -> ParsedDocument:
    source = Path(path)
    try:
        import fitz  # PyMuPDF
    except ImportError as exc:
        raise IngestError(
            "解析 PDF 需要 PyMuPDF，当前环境未安装",
            hint="pip install pymupdf（或在 .env 关掉 PDF 导入）",
        ) from exc

    from .docx_parser import KIND_HEADING, KIND_PARAGRAPH, ParsedBlock

    blocks: list[ParsedBlock] = []
    try:
        with fitz.open(source) as doc:
            for page_index, page in enumerate(doc, start=1):
                text = page.get_text("text") or ""
                for line in text.splitlines():
                    stripped = line.strip()
                    if not stripped:
                        continue
                    blocks.append(ParsedBlock(KIND_PARAGRAPH, stripped, index=len(blocks) + 1))
                if not text.strip():
                    blocks.append(
                        ParsedBlock(
                            KIND_HEADING,
                            f"第 {page_index} 页（无可提取文本）",
                            level=1,
                            index=len(blocks) + 1,
                        )
                    )
    except Exception as exc:
        raise IngestError(f"PDF 解析失败：{source.name}", hint=str(exc)[:200]) from exc

    return ParsedDocument(title=source.stem, blocks=blocks)


def parse_file(path: str | Path) -> ParsedDocument:
    """按扩展名分派；不支持的类型抛 `IngestError`。"""
    suffix = Path(path).suffix.lower()
    if suffix in SUPPORTED_SUFFIXES:
        return parse_docx(path)
    if suffix in PDF_SUFFIXES:
        return parse_pdf(path)
    raise IngestError(
        f"暂不支持的格式：{suffix or '(无扩展名)'}",
        hint="MVP 支持 .docx / .docm；.doc 请先另存为 .docx",
    )
