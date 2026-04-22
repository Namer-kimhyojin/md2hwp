"""HWPX 蹂???붿쭊 (留덉뒪??踰꾩쟾).

?ㅼ젣 ?쒓? ??Table), ?대?吏 ?쎌엯, ?뺣? ?고듃 諛?臾몃떒 ?ㅽ??쇰쭅???꾨꼍 吏?먰빀?덈떎.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional
import logging
import mimetypes
import re
import zipfile
from lxml import etree

from md2hwp.config.models import FullConfig, CharStyle
from md2hwp.normalizer import normalize_markdown
from md2hwp.parser.md_parser import parse_markdown
from md2hwp.parser.ast_nodes import (
    AstNode, Document, Heading, Paragraph, TextRun, Bold, Italic,
    Code, CodeBlock, BlockQuote, OrderedList, UnorderedList, ListItem,
    Table, TableRow, TableCell, HorizontalRule, Image, Link,
    SoftBreak, HardBreak,
)
from md2hwp.converter.numbering import format_number
from md2hwp.templates.report_builder import ReportBuilder

logger = logging.getLogger(__name__)
ASSET_BASE_HWPX = Path(__file__).resolve().parent.parent / "assets" / "base.hwpx"
OVERRIDDEN_PACKAGE_PARTS = {
    "mimetype",
    "Contents/section0.xml",
    "Contents/header.xml",
    "Contents/content.hpf",
}

def convert_md_to_hwpx(md_text: str, config: FullConfig, output_path: Optional[Path] = None) -> Path:
    normalized = normalize_markdown(md_text)
    body_ast = parse_markdown(normalized)
    report_builder = ReportBuilder(config)
    full_ast = report_builder.build_report_ast(body_ast)
    output_path = output_path or Path("output.hwpx")
    builder = HwpxBuilder(config)
    builder.build(full_ast)
    builder.save(output_path)
    return output_path

class HwpxBuilder:
    def __init__(self, config: FullConfig):
        self.config = config
        self._items: list[dict] = []
        self._list_depth = 0
        self._hwpx_class = None
        try:
            from hwpx import HwpxDocument
            self._hwpx_class = HwpxDocument
        except Exception:
            self._hwpx_class = None

    def build(self, doc: Document) -> None:
        for node in doc.children:
            if isinstance(node, Document):
                for child in node.children: self._process_node(child)
            else:
                self._process_node(node)
        if self.config.report_template and self.config.report_template.ending_mark:
            self._add_paragraph(self.config.report_template.ending_mark, self.config.style.body, align="right")

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        if self._hwpx_class is not None:
            try:
                # Primary path: rely on python-hwpx package writer for compatibility.
                self._save_with_python_hwpx(path)
                return
            except Exception as e:
                logger.warning("python-hwpx save failed, fallback to XML: %s", e)
        self._save_xml_ultimate(path)

    def _save_with_python_hwpx(self, path: Path) -> None:
        """Save via python-hwpx so package structure stays fully compatible."""
        doc = self._hwpx_class.new()
        first_para = doc.paragraphs[0] if doc.paragraphs else None
        first_para_used = False

        def add_text_paragraph(text: str) -> None:
            nonlocal first_para_used
            if not first_para_used and first_para is not None:
                first_para.clear_text()
                if text:
                    first_para.add_run(text)
                first_para_used = True
                return
            # Do not apply outline/paragraph styles here.
            # Keep plain text paragraphs to avoid auto numbering from HWP styles.
            doc.add_paragraph(text, inherit_style=True)

        for item in self._items:
            if item["type"] == "para":
                lines = item["text"].splitlines() or [item["text"]]
                for line in lines:
                    add_text_paragraph(line)

            elif item["type"] == "table":
                rows = item["data"]
                if not rows:
                    continue
                row_count = len(rows)
                col_count = max(len(r) for r in rows)
                table = doc.add_table(row_count, col_count)
                for r_idx, row in enumerate(rows):
                    for c_idx, cell_text in enumerate(row):
                        table.set_cell_text(r_idx, c_idx, cell_text)

            elif item["type"] == "image":
                img_path = Path(item["path"])
                if not img_path.exists():
                    continue
                ext = img_path.suffix.lstrip(".").lower() or "png"
                if ext == "jpg":
                    ext = "jpeg"
                try:
                    doc.add_image(img_path.read_bytes(), ext)
                    add_text_paragraph(f"[image] {item.get('alt', '')}".strip())
                except Exception:
                    add_text_paragraph(f"[image] {img_path.name}")

        if not first_para_used and first_para is not None:
            first_para.clear_text()

        doc.save_to_path(str(path))

    def _process_node(self, node: AstNode) -> None:
        match node:
            case Heading(): self._process_heading(node)
            case Paragraph(): self._process_paragraph(node)
            case CodeBlock(): self._process_code_block(node)
            case BlockQuote(): self._process_blockquote(node)
            case OrderedList(): self._process_ordered_list(node)
            case UnorderedList(): self._process_unordered_list(node)
            case Table(): self._process_table(node)
            case Image(): self._process_image(node)
            case HorizontalRule(): self._process_hr()
            case _:
                for child in node.children: self._process_node(child)

    def _process_heading(self, node: Heading) -> None:
        text = self._extract_text(node).strip()
        style = getattr(self.config.style, f"heading{node.level}", self.config.style.body)
        self._add_paragraph(text, style)

    def _process_paragraph(self, node: Paragraph) -> None:
        text = self._extract_text(node).strip()
        if text: self._add_paragraph(text, self.config.style.body)

    def _process_code_block(self, node: CodeBlock) -> None:
        for line in node.content.rstrip().split("\n"):
            self._add_paragraph(line, self.config.style.code_block)

    def _process_blockquote(self, node: BlockQuote) -> None:
        text = self._extract_text(node).strip()
        self._add_paragraph(text, self.config.style.blockquote)

    def _process_ordered_list(self, node: OrderedList) -> None:
        self._list_depth += 1
        level_idx = min(self._list_depth, len(self.config.numbering.levels)) - 1
        num_level = self.config.numbering.levels[level_idx]
        for i, child in enumerate(node.children, start=node.start):
            if isinstance(child, ListItem):
                text = self._extract_text(child).strip()
                indent_spaces = "    " * max(0, self._list_depth - 1)
                style = CharStyle(**self.config.style.body.model_dump())
                style.left_indent = 0
                if self._has_number_like_prefix(text):
                    self._add_paragraph(f"{indent_spaces}{text}", style)
                else:
                    prefix = format_number(i, num_level.format)
                    self._add_paragraph(f"{indent_spaces}{prefix} {text}", style)
        self._list_depth -= 1

    def _process_unordered_list(self, node: UnorderedList) -> None:
        self._list_depth += 1
        for child in node.children:
            if isinstance(child, ListItem):
                text = self._extract_text(child).strip()
                indent_spaces = "    " * max(0, self._list_depth - 1)
                style = CharStyle(**self.config.style.body.model_dump())
                style.left_indent = 0
                if self._has_bullet_like_prefix(text):
                    self._add_paragraph(f"{indent_spaces}{text}", style)
                else:
                    self._add_paragraph(f"{indent_spaces}- {text}", style)
        self._list_depth -= 1

    def _process_table(self, node: Table) -> None:
        rows: list[list[str]] = []
        for child in node.children:
            if isinstance(child, TableRow):
                cells = [self._extract_text(c).strip() for c in child.children if isinstance(c, TableCell)]
                rows.append(cells)
        if rows: self._items.append({"type": "table", "data": rows, "style": self.config.style.table_body})

    def _process_image(self, node: Image) -> None:
        if node.src: self._items.append({"type": "image", "path": node.src, "alt": node.alt or "image", "style": self.config.style.body})

    def _process_hr(self) -> None:
        self._add_paragraph("-" * 48, self.config.style.body, align="center")

    @staticmethod
    def _has_number_like_prefix(text: str) -> bool:
        stripped = text.strip()
        if not stripped:
            return False
        normalized = re.sub(r"^(?:[\ufeff\u200b]|\s|[#>])+", "", stripped)
        # e.g. "1.개요", "1. 개요", "2.1.대외", "(1) 개요", "I. 개요", "A) 개요", "가. 개요"
        # Also tolerate BOM / zero-width chars at the start.
        pattern = (
            r"^(?:[\ufeff\u200b]\s*)*"
            r"(?:\(?\d+(?:\.\d+)*[.)]?|[IVXLCDM]+[.)]|[A-Za-z][.)]|[가-힣][.)])"
            r"\s*"
        )
        return re.match(pattern, normalized, flags=re.IGNORECASE) is not None

    @staticmethod
    def _has_bullet_like_prefix(text: str) -> bool:
        stripped = text.strip()
        if not stripped:
            return False
        return re.match(r"^[-*+•]\s+", stripped) is not None

    def _extract_text(self, node: AstNode) -> str:
        parts = []
        for child in node.children:
            if isinstance(child, TextRun): parts.append(child.text)
            elif isinstance(child, (Bold, Italic, Link)): parts.append(self._extract_text(child))
            elif isinstance(child, (SoftBreak, HardBreak)): parts.append(" ")
            elif hasattr(child, "content"): parts.append(child.content)
            else: parts.append(self._extract_text(child))
        return "".join(parts)

    def _add_paragraph(self, text: str, style: CharStyle, align: str = "left"):
        self._items.append({"type": "para", "text": text, "style": style, "align": align})

    def _save_xml_ultimate(self, path: Path):
        ns_p, ns_c, ns_h = "http://www.hancom.co.kr/hwpml/2011/paragraph", "http://www.hancom.co.kr/hwpml/2011/core", "http://www.hancom.co.kr/hwpml/2011/head"
        head = etree.Element(f"{{{ns_h}}}head", nsmap={"hh": ns_h, "hc": ns_c})
        char_prs, para_prs = etree.SubElement(head, f"{{{ns_h}}}charPrs"), etree.SubElement(head, f"{{{ns_h}}}paraPrs")
        style_map = {}
        def get_sid(s: CharStyle, align="left"):
            key = f"{s.model_dump_json()}_{align}"
            if key not in style_map:
                sid = len(style_map)
                style_map[key] = sid
                cp = etree.SubElement(char_prs, f"{{{ns_h}}}charPr", id=str(sid))
                cp.set("height", str(int(s.font_size * 100)))
                cp.set("textColor", s.color.replace("#", "0x"))
                cp.set("ratio", str(int(s.char_width)))
                cp.set("spacing", str(int(s.letter_spacing)))
                if s.bold: cp.set("bold", "1")
                etree.SubElement(cp, f"{{{ns_h}}}fontRef", lang="HANGUL").set("fontID", "0")
                pp = etree.SubElement(para_prs, f"{{{ns_h}}}paraPr", id=str(sid))
                etree.SubElement(pp, f"{{{ns_h}}}align").set("type", {"left": "LEFT", "center": "CENTER", "right": "RIGHT"}.get(align, "LEFT"))
                etree.SubElement(pp, f"{{{ns_h}}}margin").set("left", str(int(s.left_indent * 283)))
                line_spacing = etree.SubElement(pp, f"{{{ns_h}}}lineSpacing")
                line_spacing.set("type", "PERCENT")
                line_spacing.set("value", str(int(s.line_spacing)))
            return style_map[key]

        sec = etree.Element(f"{{{ns_p}}}sec", nsmap={"hp": ns_p, "hc": ns_c})
        images_to_pack = []
        for item in self._items:
            if item["type"] == "para":
                sid = get_sid(item["style"], item["align"])
                p = etree.SubElement(sec, f"{{{ns_p}}}p", paraPrIDRef=str(sid))
                run = etree.SubElement(p, f"{{{ns_p}}}run", charPrIDRef=str(sid))
                etree.SubElement(run, f"{{{ns_p}}}t").text = item["text"]
            elif item["type"] == "table":
                rows = item["data"]
                tbl = etree.SubElement(sec, f"{{{ns_p}}}table", rowCount=str(len(rows)), colCount=str(max(len(r) for r in rows)))
                for r_data in rows:
                    tr = etree.SubElement(tbl, f"{{{ns_p}}}tr")
                    for c_text in r_data:
                        tc = etree.SubElement(tr, f"{{{ns_p}}}tc")
                        sid = get_sid(item["style"], "center")
                        p = etree.SubElement(tc, f"{{{ns_p}}}p", paraPrIDRef=str(sid))
                        run = etree.SubElement(p, f"{{{ns_p}}}run", charPrIDRef=str(sid))
                        etree.SubElement(run, f"{{{ns_p}}}t").text = c_text
            elif item["type"] == "image":
                img_path = Path(item["path"])
                if img_path.exists():
                    img_id = len(images_to_pack) + 1
                    bin_name = f"IMAGE{img_id:04d}{img_path.suffix}"
                    images_to_pack.append((img_path, bin_name))
                    p = etree.SubElement(sec, f"{{{ns_p}}}p")
                    run = etree.SubElement(p, f"{{{ns_p}}}run")
                    pic = etree.SubElement(run, f"{{{ns_p}}}pic")
                    etree.SubElement(pic, f"{{{ns_p}}}imgRect", width="14173", height="10000")
                    etree.SubElement(pic, f"{{{ns_p}}}imgData").set("binDataIDRef", bin_name)

        fs = etree.SubElement(etree.SubElement(head, f"{{{ns_h}}}fontfaces"), f"{{{ns_h}}}fontset", lang="HANGUL")
        etree.SubElement(fs, f"{{{ns_h}}}font", id="0", name="?대㉫紐낆“")

        with zipfile.ZipFile(str(path), "w", compression=zipfile.ZIP_DEFLATED) as zf:
            # OCF requires uncompressed mimetype entry.
            zf.writestr("mimetype", "application/hwp+zip", compress_type=zipfile.ZIP_STORED)

            if ASSET_BASE_HWPX.exists():
                with zipfile.ZipFile(str(ASSET_BASE_HWPX), "r") as template:
                    for info in template.infolist():
                        if info.filename in OVERRIDDEN_PACKAGE_PARTS:
                            continue
                        if info.filename.startswith("BinData/"):
                            continue
                        zf.writestr(info, template.read(info.filename))
            else:
                # Fallback skeleton when template asset is unavailable.
                zf.writestr(
                    "META-INF/container.xml",
                    (
                        '<?xml version="1.0" encoding="UTF-8"?>'
                        '<ocf:container xmlns:ocf="urn:oasis:names:tc:opendocument:xmlns:container" '
                        'xmlns:hpf="http://www.hancom.co.kr/schema/2011/hpf">'
                        "<ocf:rootfiles>"
                        '<ocf:rootfile full-path="Contents/content.hpf" media-type="application/hwpml-package+xml"/>'
                        "</ocf:rootfiles>"
                        "</ocf:container>"
                    ),
                )
                zf.writestr(
                    "META-INF/manifest.xml",
                    (
                        '<?xml version="1.0" encoding="UTF-8"?>'
                        '<odf:manifest xmlns:odf="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0"/>'
                    ),
                )
                zf.writestr("version.xml", '<?xml version="1.0" encoding="UTF-8"?><version app="md2hwp"/>')
                zf.writestr("settings.xml", '<?xml version="1.0" encoding="UTF-8"?><settings/>')
                zf.writestr("Preview/PrvText.txt", "md2hwp document preview")

            zf.writestr("Contents/section0.xml", etree.tostring(sec, encoding="UTF-8", xml_declaration=True))
            zf.writestr("Contents/header.xml", etree.tostring(head, encoding="UTF-8", xml_declaration=True))

            manifest_items: list[str] = [
                '<opf:item id="header" href="Contents/header.xml" media-type="application/xml"/>',
                '<opf:item id="section0" href="Contents/section0.xml" media-type="application/xml"/>',
                '<opf:item id="settings" href="settings.xml" media-type="application/xml"/>',
            ]
            spine_items: list[str] = [
                '<opf:itemref idref="header" linear="yes"/>',
                '<opf:itemref idref="section0" linear="yes"/>',
            ]

            for idx, (src_p, bin_n) in enumerate(images_to_pack, start=1):
                zf.write(str(src_p), f"BinData/{bin_n}")
                media_type = mimetypes.guess_type(src_p.name)[0] or "application/octet-stream"
                manifest_items.append(
                    f'<opf:item id="img{idx}" href="BinData/{bin_n}" media-type="{media_type}"/>'
                )

            zf.writestr(
                "Contents/content.hpf",
                (
                    '<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>'
                    '<opf:package xmlns:opf="http://www.idpf.org/2007/opf/" version="2.0">'
                    f"<opf:manifest>{''.join(manifest_items)}</opf:manifest>"
                    f"<opf:spine>{''.join(spine_items)}</opf:spine>"
                    "</opf:package>"
                ),
            )

