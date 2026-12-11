"""Word(.docx) 解析器：标准库直读 OOXML，零第三方依赖。

产出的块序列严格保持**文档顺序**，因为切片要依赖顺序来判定"同一章节内"。

覆盖范围（MVP 只做这些，够用且可测）：
- 标题层级：`w:pStyle` 的 styleId / styles.xml 里的 style 名（`heading 1`/`标题 1`）、
  `w:pPr/w:outlineLvl`（0 起）；
- 段落正文：按 run 顺序拼 `w:t`，`w:tab` → 空格，`w:br` → 换行；
- 表格：`w:tbl` → 逐行逐格取文本，渲染成 `a | b | c` 的纯文本（切片按段落处理）；
- 图片说明：`w:drawing` / `w:pict` 上的 `descr` / `name` / `title` / `alt` 属性；
- 文档属性：`docProps/core.xml` 的标题、作者、创建时间（用作 `Document` 的补充元数据）。

不做的事（避免过度设计）：样式继承解析、文本框、脚注、域代码、修订痕迹的取舍、
复杂编号列表语义。这些在真实文档里出现时按普通段落处理，不影响检索可用性。
"""

from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from xml.etree import ElementTree as ET

from .errors import IngestError

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
DC = "{http://purl.org/dc/elements/1.1/}"
DCTERMS = "{http://purl.org/dc/terms/}"
CP = "{http://schemas.openxmlformats.org/package/2006/metadata/core-properties}"

HEADING_ID_RE = re.compile(r"^(?:heading|Heading|标题)\s*(\d+)$")
HEADING_NAME_RE = re.compile(r"(?:heading|标题)\s*([1-9])", re.IGNORECASE)

KIND_HEADING = "heading"
KIND_PARAGRAPH = "paragraph"
KIND_TABLE = "table"
KIND_IMAGE = "image"

MAX_BLOCKS = 20000  # 保护：异常文档（如整本书贴进来）不至于把 API 拖死


@dataclass(slots=True)
class ParsedBlock:
    """一个有序块。`level` 仅标题有意义（1 起）。"""

    kind: str
    text: str
    level: int = 0
    style: str = ""
    #: 1 起的块序号，用于生成 `source_locator`（如 `para12-18`）
    index: int = 0


@dataclass(slots=True)
class ParsedDocument:
    title: str
    blocks: list[ParsedBlock] = field(default_factory=list)
    author: str = ""
    created_at: datetime | None = None
    #: 解析过程中的非致命提示（如"第 3 个表格为空"），进日志不进错误字段
    warnings: list[str] = field(default_factory=list)

    @property
    def text_length(self) -> int:
        return sum(len(block.text) for block in self.blocks)

    @property
    def heading_count(self) -> int:
        return sum(1 for block in self.blocks if block.kind == KIND_HEADING)


def _localname(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _read_xml(archive: zipfile.ZipFile, name: str) -> ET.Element | None:
    try:
        with archive.open(name) as handle:
            return ET.fromstring(handle.read())
    except KeyError:
        return None
    except ET.ParseError as exc:  # 损坏的 XML
        raise IngestError(f"文档内部 XML 解析失败：{name}", hint=str(exc)) from exc


def _style_levels(archive: zipfile.ZipFile) -> dict[str, tuple[int, str]]:
    """styleId → (标题层级, 样式名)。只有标题样式会进这张表。"""
    mapping: dict[str, tuple[int, str]] = {}
    root = _read_xml(archive, "word/styles.xml")
    if root is None:
        return mapping
    for style in root.findall(f"{W}style"):
        style_id = style.get(f"{W}styleId") or ""
        name_el = style.find(f"{W}name")
        name = (name_el.get(f"{W}val") if name_el is not None else "") or ""
        level = 0
        match = HEADING_NAME_RE.search(name) or HEADING_ID_RE.match(style_id)
        if match:
            level = int(match.group(1))
        else:
            outline = style.find(f"{W}pPr/{W}outlineLvl")
            if outline is not None:
                try:
                    level = int(outline.get(f"{W}val") or 0) + 1
                except ValueError:
                    level = 0
        if level:
            mapping[style_id] = (level, name or style_id)
    return mapping


def _paragraph_text(paragraph: ET.Element) -> str:
    parts: list[str] = []
    for node in paragraph.iter():
        tag = _localname(node.tag)
        if tag == "t" and node.text:
            parts.append(node.text)
        elif tag == "tab":
            parts.append(" ")
        elif tag in ("br", "cr"):
            parts.append("\n")
    return "".join(parts)


def _image_caption(paragraph: ET.Element) -> str:
    """从 drawing/pict 的属性里取图片说明（Word 里叫"替换文字"）。"""
    for node in paragraph.iter():
        if _localname(node.tag) not in ("docPr", "inline", "anchor", "shape", "imagedata"):
            continue
        for key in ("descr", "title", "alt", "name"):
            value = (node.get(key) or "").strip()
            if value:
                return value
        for attr, value in node.attrib.items():
            if _localname(attr) in ("descr", "title", "alt") and value.strip():
                return value.strip()
    return ""


def _has_drawing(paragraph: ET.Element) -> bool:
    return any(_localname(node.tag) in ("drawing", "pict", "object") for node in paragraph.iter())


def _table_text(table: ET.Element) -> str:
    rows: list[str] = []
    for row in table.findall(f"{W}tr"):
        cells: list[str] = []
        for cell in row.findall(f"{W}tc"):
            cell_parts = [_paragraph_text(p).strip() for p in cell.findall(f"{W}p")]
            text = " ".join(part for part in cell_parts if part)
            cells.append(text)
        if any(cells):
            rows.append(" | ".join(cells))
    return "\n".join(rows)


def _paragraph_heading(
    paragraph: ET.Element, styles: dict[str, tuple[int, str]]
) -> tuple[int, str]:
    ppr = paragraph.find(f"{W}pPr")
    if ppr is None:
        return 0, ""
    style_el = ppr.find(f"{W}pStyle")
    if style_el is None:
        return 0, ""
    style_id = style_el.get(f"{W}val") or ""
    if style_id in styles:
        level, name = styles[style_id]
        return level, name
    match = HEADING_ID_RE.match(style_id)
    if match:
        return int(match.group(1)), style_id
    return 0, style_id


def _core_properties(archive: zipfile.ZipFile) -> tuple[str, str, datetime | None]:
    root = _read_xml(archive, "docProps/core.xml")
    if root is None:
        return "", "", None
    title = (root.findtext(f"{DC}title") or "").strip()
    author = (root.findtext(f"{DC}creator") or "").strip()
    created: datetime | None = None
    raw = root.findtext(f"{DCTERMS}created") or ""
    if raw:
        try:
            created = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            created = None
    return title, author, created


def parse_docx(path: str | Path) -> ParsedDocument:
    """解析 .docx；失败抛 `IngestError`（带人话原因与排查提示）。"""
    source = Path(path)
    if not source.exists():
        raise IngestError(f"文件不存在：{source}")
    if source.suffix.lower() not in (".docx", ".docm"):
        raise IngestError(
            f"不是 Word 2007+ 格式：{source.name}",
            hint=".doc（97-2003）请先用 Word 另存为 .docx",
        )

    try:
        archive = zipfile.ZipFile(source)
    except zipfile.BadZipFile as exc:
        raise IngestError(
            f"文件损坏或不是真正的 docx：{source.name}", hint="可能下载不完整或扩展名被改过"
        ) from exc

    with archive:
        document = _read_xml(archive, "word/document.xml")
        if document is None:
            raise IngestError(
                f"{source.name} 缺少 word/document.xml", hint="疑似加密或用第三方工具生成"
            )
        styles = _style_levels(archive)
        doc_title, author, created_at = _core_properties(archive)

        body = document.find(f"{W}body")
        if body is None:
            raise IngestError(f"{source.name} 缺少 body 节点")

        blocks: list[ParsedBlock] = []
        warnings: list[str] = []
        index = 0
        for element in body:
            tag = _localname(element.tag)
            if tag == "p":
                index += 1
                level, style_name = _paragraph_heading(element, styles)
                text = _paragraph_text(element).strip()
                if level and text:
                    blocks.append(
                        ParsedBlock(KIND_HEADING, text, level=level, style=style_name, index=index)
                    )
                    continue
                if text:
                    blocks.append(ParsedBlock(KIND_PARAGRAPH, text, style=style_name, index=index))
                    continue
                if _has_drawing(element):
                    caption = _image_caption(element)
                    blocks.append(
                        ParsedBlock(KIND_IMAGE, caption or "（无说明的图片）", index=index)
                    )
                continue
            if tag == "tbl":
                index += 1
                table_text = _table_text(element)
                if table_text:
                    blocks.append(ParsedBlock(KIND_TABLE, table_text, index=index))
                else:
                    warnings.append(f"第 {index} 个表格为空，已跳过")
                continue
            # sectPr / sdt / bookmark 等容器节点：不产生块

            if len(blocks) > MAX_BLOCKS:
                raise IngestError(
                    f"文档块数超过上限 {MAX_BLOCKS}",
                    hint="请拆分后导入，或确认文件是否正常",
                )

    title = doc_title or next(
        (block.text for block in blocks if block.kind == KIND_HEADING), source.stem
    )
    return ParsedDocument(
        title=title.strip(),
        blocks=blocks,
        author=author,
        created_at=created_at,
        warnings=warnings,
    )
