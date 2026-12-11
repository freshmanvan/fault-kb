"""极简 .docx 生成器（标准库）。

**不参与业务逻辑**，只服务两类场景：
1. 单元测试夹具：`build_docx()` 造出可控结构（标题层级/表格/图片说明）；
2. 样例数据：`scripts/make-sample-docs.py` 生成可导入的演示文档。

生产解析走 `docx_parser.py`，与本模块无耦合：一个写、一个读，互相验证。
"""

from __future__ import annotations

import zipfile
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from xml.sax.saxutils import escape

CONTENT_TYPES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>
<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>
</Types>"""

ROOT_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>
</Relationships>"""

DOC_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
</Relationships>"""

STYLES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:pPr><w:outlineLvl w:val="0"/></w:pPr></w:style>
<w:style w:type="paragraph" w:styleId="Heading2"><w:name w:val="heading 2"/><w:pPr><w:outlineLvl w:val="1"/></w:pPr></w:style>
<w:style w:type="paragraph" w:styleId="Heading3"><w:name w:val="heading 3"/><w:pPr><w:outlineLvl w:val="2"/></w:pPr></w:style>
</w:styles>"""

NS = (
    'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
    'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"'
)


def _core_xml(title: str, author: str) -> str:
    stamp = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        "<cp:coreProperties "
        'xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" '
        'xmlns:dcterms="http://purl.org/dc/terms/">'
        f"<dc:title>{escape(title)}</dc:title>"
        f"<dc:creator>{escape(author)}</dc:creator>"
        f'<dcterms:created xsi:type="dcterms:W3CDTF" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
        f"{stamp}</dcterms:created>"
        "</cp:coreProperties>"
    )


def _para(text: str, style_id: str = "") -> str:
    ppr = f'<w:pPr><w:pStyle w:val="{style_id}"/></w:pPr>' if style_id else ""
    body = escape(text)
    return f'<w:p>{ppr}<w:r><w:t xml:space="preserve">{body}</w:t></w:r></w:p>'


def _table(rows: Iterable[Iterable[str]]) -> str:
    cells_xml = []
    for row in rows:
        cells = "".join(
            f'<w:tc><w:p><w:r><w:t xml:space="preserve">{escape(str(cell))}</w:t></w:r></w:p></w:tc>'
            for cell in row
        )
        cells_xml.append(f"<w:tr>{cells}</w:tr>")
    return f"<w:tbl>{''.join(cells_xml)}</w:tbl>"


def _image(descr: str) -> str:
    # 只放 alt 文本（docPr），不真正嵌图：解析器关心的是"说明文字"
    return (
        '<w:p><w:r><w:drawing><wp:inline><wp:docPr id="1" name="图片 1" '
        f'descr="{escape(descr)}"/></wp:inline></w:drawing></w:r></w:p>'
    )


def build_docx(
    path: str | Path,
    *,
    title: str = "样例文档",
    author: str = "kb-sample",
    headings: Iterable[tuple[int, str]] | None = None,
    paragraphs: Iterable[str] | None = None,
    tables: Iterable[Iterable[Iterable[str]]] | None = None,
    images: Iterable[str] | None = None,
) -> Path:
    """生成一个结构可控的 .docx。

    传参顺序不决定文档顺序；需要精细顺序时用 `build_docx_from_blocks()`。
    """
    blocks: list[tuple[str, object]] = []
    for level, text in headings or []:
        blocks.append(("heading", (level, text)))
    for text in paragraphs or []:
        blocks.append(("paragraph", text))
    for rows in tables or []:
        blocks.append(("table", rows))
    for descr in images or []:
        blocks.append(("image", descr))
    return build_docx_from_blocks(path, blocks, title=title, author=author)


def build_docx_from_blocks(
    path: str | Path,
    blocks: Iterable[tuple[str, object]],
    *,
    title: str = "样例文档",
    author: str = "kb-sample",
) -> Path:
    """按给定顺序写文档。`blocks` 项为 `(kind, payload)`：
    `("heading", (level, text))` / `("paragraph", text)` / `("table", rows)` / `("image", descr)`。
    """
    body: list[str] = []
    for kind, payload in blocks:
        if kind == "heading":
            level, text = payload  # type: ignore[misc]
            body.append(_para(str(text), f"Heading{max(1, min(3, int(level)))}"))
        elif kind == "paragraph":
            body.append(_para(str(payload)))
        elif kind == "table":
            body.append(_table(payload))  # type: ignore[arg-type]
        elif kind == "image":
            body.append(_image(str(payload)))
        else:
            raise ValueError(f"未知块类型：{kind}")

    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        f"<w:document {NS}><w:body>{''.join(body)}</w:body></w:document>"
    )

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", CONTENT_TYPES)
        archive.writestr("_rels/.rels", ROOT_RELS)
        archive.writestr("word/_rels/document.xml.rels", DOC_RELS)
        archive.writestr("word/styles.xml", STYLES)
        archive.writestr("word/document.xml", document)
        archive.writestr("docProps/core.xml", _core_xml(title, author))
    return target
