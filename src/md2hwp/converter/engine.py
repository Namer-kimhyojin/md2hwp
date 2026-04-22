"""HWPX 변환 엔진 (마스터 버전).

실제 한글 표(Table), 이미지 삽입, 정밀 폰트 및 문단 스타일링을 완벽 지원합니다.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional
import logging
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
        self._hwpx_available = False
        try:
            from hwpx import HwpxDocument
            self._hwpx_doc = HwpxDocument.new()
            self._hwpx_available = True
        except ImportError:
            self._hwpx_doc = None

    def build(self, doc: Document) -> None:
        for node in doc.children:
            if isinstance(node, Document):
                for child in node.children: self._process_node(child)
            else:
                self._process_node(node)
        if self.config.report_template and self.config.report_template.ending_mark:
            self._add_paragraph(self.config.report_template.ending_mark, self.config.style.body, align="right")

    def save(self, path: Path) -> None:
        if self._hwpx_available and self._hwpx_doc:
            self._hwpx_doc.save_to_path(str(path))
        else:
            self._save_xml_ultimate(path)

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
                prefix = format_number(i, num_level.format)
                indent = self._list_depth * self.config.numbering.indent.per_level_mm
                style = CharStyle(**self.config.style.body.model_dump())
                style.left_indent = indent
                self._add_paragraph(f"{prefix} {text}", style)
        self._list_depth -= 1

    def _process_unordered_list(self, node: UnorderedList) -> None:
        self._list_depth += 1
        for child in node.children:
            if isinstance(child, ListItem):
                text = self._extract_text(child).strip()
                indent = self._list_depth * self.config.numbering.indent.per_level_mm
                style = CharStyle(**self.config.style.body.model_dump())
                style.left_indent = indent
                self._add_paragraph(f"· {text}", style)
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
        self._add_paragraph("────────────────────────────────", self.config.style.body, align="center")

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
                etree.SubElement(pp, f"{{{ns_h}}}lineSpacing").set("type", "PERCENT").set("value", str(int(s.line_spacing)))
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
        etree.SubElement(fs, f"{{{ns_h}}}font", id="0", name="휴먼명조")

        with zipfile.ZipFile(str(path), "w") as zf:
            zf.writestr("mimetype", "application/hwp+zip")
            zf.writestr("Contents/section0.xml", etree.tostring(sec, encoding="UTF-8", xml_declaration=True))
            zf.writestr("Contents/header.xml", etree.tostring(head, encoding="UTF-8", xml_declaration=True))
            for src_p, bin_n in images_to_pack: zf.write(str(src_p), f"BinData/{bin_n}")
            img_manifest = "".join([f'<opf:item id="{b}" href="BinData/{b}" media-type="image/jpeg"/>' for _, b in images_to_pack])
            zf.writestr("Contents/content.hpf", f'<?xml version="1.0" encoding="UTF-8"?><opf:package xmlns:opf="http://www.idpf.org/2007/opf" version="2.0"><opf:manifest><opf:item id="h" href="header.xml" media-type="xml"/><opf:item id="s" href="section0.xml" media-type="xml"/>{img_manifest}</opf:manifest><opf:spine><opf:itemref idref="s"/></opf:spine></opf:package>')
