"""知识入库（I2）：解析 → 切片 → 索引。

术语：
- **解析（parse）**：把 Word/PDF 变成有序的块（标题/段落/表格/图片说明）；
- **切片（chunk）**：按章节切出检索最小单元，并写 `source_locator` 让答案能定位回原文；
- **索引（index）**：分词后写 `document_chunk.tsv`（关键词）与 `embedding`（向量）。

设计取舍：解析器**不引 python-docx**，直接读 OOXML（.docx = zip + XML）。
理由：目标机器离线安装、依赖越少越稳；且解析逻辑完全可单测（标准库造夹具即可）。
PDF 依赖较重（PyMuPDF），做成可选依赖，缺失时明确报错而不是给出空正文。
"""

from .chunker import Chunk, chunk_document
from .docx_parser import ParsedBlock, ParsedDocument, parse_docx
from .errors import IngestError
from .registry import SUPPORTED_SUFFIXES, parse_file

__all__ = [
    "SUPPORTED_SUFFIXES",
    "Chunk",
    "IngestError",
    "ParsedBlock",
    "ParsedDocument",
    "chunk_document",
    "parse_docx",
    "parse_file",
]
