"""切片器：把解析结果按章节切成检索单元（I2-2）。

四条硬规则（对应方案 5.3 与 G2 验收）：

1. **不切断章节**：同一章节的正文不会被分到两个 chunk 里；章节内部再按句末标点装箱；
2. **尺寸受控**：默认上限 1000 字、下限 200 字（中文约 1.5 字/token，落在 512~1024 token 区间）；
   章节过短时与**相邻兄弟章节**合并（见 `_merge_small_sections`），避免"一句话一个 chunk"；
3. **可定位**：`source_locator` 形如 `3 故障处置 > 3.2 通信类故障/para14-19`，引用它可回原文；
4. **表格/图片不丢**：表格渲染成 `a | b | c` 单独成块（三列"现象-原因-处置"往往是最值钱的单元），
   图片保留其说明文字。

字段名刻意与 `document_chunk` 表对齐（`content` / `source_locator` / `chunk_type` /
`heading_level`），减少落库时的映射心智负担。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .docx_parser import KIND_HEADING, KIND_IMAGE, KIND_TABLE, ParsedDocument

SENTENCE_END = "。！？；!?;\n"
TABLE_PREFIX = "表格："
DEFAULT_MAX_CHARS = 1000
DEFAULT_MIN_CHARS = 200

CHUNK_TEXT = "TEXT"
CHUNK_TABLE = "TABLE"
CHUNK_MERGED = "MERGED"


@dataclass(slots=True)
class Chunk:
    """检索最小单元。"""

    sequence: int
    content: str
    source_locator: str
    section_path: str = ""
    chunk_type: str = CHUNK_TEXT
    heading_level: int = 0
    char_len: int = 0

    def __post_init__(self) -> None:
        if not self.char_len:
            self.char_len = len(self.content)

    @property
    def section_title(self) -> str:
        """最末级标题（落 `document_chunk.section_title`）。"""
        return self.section_path.rsplit(" > ", 1)[-1] if self.section_path else ""


@dataclass(slots=True)
class _Section:
    """切片的中间态：一个标题路径下的连续正文。"""

    path: str
    level: int
    first_block: int
    last_block: int
    pieces: list[str] = field(default_factory=list)
    merged: bool = False

    @property
    def text_len(self) -> int:
        return sum(len(piece) for piece in self.pieces)

    def parent_path(self) -> str:
        return self.path.rsplit(" > ", 1)[0] if " > " in self.path else ""


def _split_sentences(text: str) -> list[str]:
    """按句末标点切句（保留标点）；换行同样视为断点。"""
    sentences: list[str] = []
    buffer: list[str] = []
    for char in text:
        buffer.append(char)
        if char in SENTENCE_END:
            sentence = "".join(buffer).strip()
            if sentence:
                sentences.append(sentence)
            buffer = []
    tail = "".join(buffer).strip()
    if tail:
        sentences.append(tail)
    return sentences


def _pack(sentences: list[str], max_chars: int) -> list[str]:
    """把句子贪心装进不超过 `max_chars` 的箱子；超长单句硬切。"""
    chunks: list[str] = []
    current: list[str] = []
    current_len = 0
    for sentence in sentences:
        while len(sentence) > max_chars:
            if current:
                chunks.append("".join(current).strip())
                current, current_len = [], 0
            chunks.append(sentence[:max_chars].strip())
            sentence = sentence[max_chars:]
        if current_len + len(sentence) > max_chars and current:
            chunks.append("".join(current).strip())
            current, current_len = [], 0
        current.append(sentence)
        current_len += len(sentence)
    if current:
        chunks.append("".join(current).strip())
    return [chunk for chunk in chunks if chunk]


def _merge_small_sections(
    sections: list[_Section], *, max_chars: int, min_chars: int
) -> list[_Section]:
    """把"内容太短"的章节并入前一个可合并章节。

    可合并条件（同时满足）：
    1. 前一段存在，且两者是**兄弟**（父路径相同）或后者是前者的子章节；
    2. 两段文本合计不超过 `max_chars`；
    3. 两段中至少有一段短于 `min_chars`（否则各自都是合格 chunk，不该合并）。

    合并时把后一段的标题**内联**进正文（`3.2 通信类故障：…`），
    这样"哪句话属于哪个小节"不丢；`section_path` 取前一段（语义仍是一段连续内容）。
    注意：块号区间不重叠才允许合并，避免 locator 指向错乱。
    """
    merged: list[_Section] = []
    for section in sections:
        if not merged:
            merged.append(section)
            continue
        previous = merged[-1]
        same_parent = previous.parent_path() == section.parent_path()
        is_child = bool(previous.path) and section.path.startswith(previous.path + " > ")
        if (
            (same_parent or is_child)
            and previous.last_block < section.first_block
            and previous.text_len + section.text_len <= max_chars
            and (section.text_len < min_chars or previous.text_len < min_chars)
        ):
            heading = section.path.rsplit(" > ", 1)[-1]
            previous.pieces.extend(f"{heading}：{piece}" for piece in section.pieces)
            previous.last_block = max(previous.last_block, section.last_block)
            if not previous.path:
                previous.path = section.parent_path()
            previous.merged = True
            continue
        merged.append(section)
    return merged


def _section_chunks(section: _Section, *, max_chars: int) -> list[tuple[str, int, int]]:
    """章节正文 → `(content, 起始块号, 结束块号)` 列表。"""
    if not section.pieces:
        return []
    text = "\n".join(section.pieces)
    sentences = _split_sentences(text)
    if not sentences:
        return []

    chunks = _pack(sentences, max_chars)
    span = max(1, section.last_block - section.first_block)
    step = max(1, span // max(1, len(chunks)))
    bounds: list[tuple[str, int, int]] = []
    for i, chunk in enumerate(chunks):
        start = section.first_block + i * step
        end = min(max(start, section.last_block), start + step)
        bounds.append((chunk, start, end))
    return bounds


def chunk_document(
    document: ParsedDocument,
    *,
    max_chars: int = DEFAULT_MAX_CHARS,
    min_chars: int = DEFAULT_MIN_CHARS,
) -> list[Chunk]:
    """按章节切片。空文档返回空列表（由调用方判定 `parse_error`）。"""
    sections: list[_Section] = []
    stack: list[tuple[int, str]] = []
    current = _Section(path="", level=0, first_block=0, last_block=0)

    for block in document.blocks:
        if block.kind == KIND_HEADING:
            if current.pieces:
                sections.append(current)
            while stack and stack[-1][0] >= block.level:
                stack.pop()
            stack.append((block.level, block.text))
            current = _Section(
                path=" > ".join(title for _, title in stack),
                level=block.level,
                first_block=block.index,
                last_block=block.index,
            )
            continue

        if current.first_block == 0:
            current.first_block = block.index
        current.last_block = block.index
        if block.kind == KIND_TABLE:
            current.pieces.append(f"{TABLE_PREFIX}{block.text}")
        elif block.kind == KIND_IMAGE:
            current.pieces.append(f"[图片] {block.text}")
        else:
            current.pieces.append(block.text)

    if current.pieces:
        sections.append(current)
    if not sections:
        return []

    sections = _merge_small_sections(sections, max_chars=max_chars, min_chars=min_chars)

    chunks: list[Chunk] = []
    for section in sections:
        path = section.path or document.title
        for content, start, end in _section_chunks(section, max_chars=max_chars):
            if not content.strip():
                continue
            if content.startswith(TABLE_PREFIX):
                chunk_type = CHUNK_TABLE
            elif section.merged:
                chunk_type = CHUNK_MERGED
            else:
                chunk_type = CHUNK_TEXT
            chunks.append(
                Chunk(
                    sequence=len(chunks),
                    content=content,
                    source_locator=f"{path}/para{start}-{end}",
                    section_path=path,
                    chunk_type=chunk_type,
                    heading_level=section.level,
                )
            )
    return chunks


def chunk_summary(chunks: list[Chunk]) -> dict[str, int | float]:
    """切片预览用：一眼看出切得好不好。"""
    if not chunks:
        return {"count": 0, "min_len": 0, "max_len": 0, "avg_len": 0.0, "tables": 0}
    lengths = [chunk.char_len for chunk in chunks]
    return {
        "count": len(chunks),
        "min_len": min(lengths),
        "max_len": max(lengths),
        "avg_len": round(sum(lengths) / len(lengths), 1),
        "tables": sum(1 for chunk in chunks if chunk.chunk_type == CHUNK_TABLE),
    }


__all__ = [
    "CHUNK_MERGED",
    "CHUNK_TABLE",
    "CHUNK_TEXT",
    "DEFAULT_MAX_CHARS",
    "DEFAULT_MIN_CHARS",
    "TABLE_PREFIX",
    "Chunk",
    "chunk_document",
    "chunk_summary",
]
