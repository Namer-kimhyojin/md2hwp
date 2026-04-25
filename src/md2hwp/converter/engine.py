"""HWPX 蹂???붿쭊 (留덉뒪??踰꾩쟾).

?ㅼ젣 ?쒓? ??Table), ?대?吏 ?쎌엯, ?뺣? ?고듃 諛?臾몃떒 ?ㅽ??쇰쭅???꾨꼍 吏?먰빀?덈떎.
"""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Optional
import logging
import mimetypes
import re
import unicodedata
import zipfile
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from lxml import etree

from md2hwp.config.models import BorderStyle, CharStyle, FullConfig, TableStyle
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
_HWPX_FALLBACK_WARNING_PATTERNS = (
    "manifest에서 masterPage를 찾지 못해",
    "manifest에서 history를 찾지 못해",
    "manifest에서 version 파트를 찾지 못해",
)
_NUMBER_LIKE_PREFIX_PATTERN = re.compile(
    r"^(?:[\ufeff\u200b]|\s|[#>])*"
    r"(?:"
    # 숫자 단독/복합 (1. / 1) / (1) / 1-1. / 1-1-2. 등)
    r"\(?\d+(?:[\-.:]\d+)*[.):]?"
    r"|[IVXLCDM]{1,7}[.)]"  # 로마자 대문자
    r"|\([IVXivx]{1,7}\)"  # 로마자 온괄호
    r"|[ivxlcdm]{1,7}[.)]"  # 로마자 소문자
    r"|[A-Za-z][.)]"        # 알파벳 단일
    r"|\([A-Za-z]{1,3}\)" # 알파벳 온괄호
    r"|[가-힣][.)]"          # 한글 단일
    r"|\([가-힣]{1,2}\)"   # 한글 온괄호
    r"|[\u2460-\u2473]"    # 원문자 ①~⑳
    r"|[\u3200-\u321d]"    # 괄호형 한글 자모 ㈀~㈝
    r")"
    r"\s*",
    flags=re.IGNORECASE,
)
_BULLET_LIKE_PREFIX_PATTERN = re.compile(
    r"^(?:[\ufeff\u200b]|\s|[#>])*(?:[-*+•·◦○●■□※ㅇ▷▶→])\s+"
)
# 행정 기호가 항목 텍스트 맨 앞에 단독으로 오는 패턴 (inline 위계 기호)
_INLINE_ADMIN_SYMBOL_RE = re.compile(r"^(□|○|ㅇ|-|·|•|※)\s+")
_ADMIN_SYMBOL_RANK: dict[str, int] = {
    "□": 1, "○": 2, "ㅇ": 2, "-": 3, "·": 4, "•": 4, "※": 5,
}


class _HwpxFallbackWarningFilter(logging.Filter):
    """Suppress known noisy fallback warnings from python-hwpx internals."""

    def filter(self, record: logging.LogRecord) -> bool:  # pragma: no cover - trivial
        if record.levelno < logging.WARNING:
            return True
        message = record.getMessage()
        return not any(pattern in message for pattern in _HWPX_FALLBACK_WARNING_PATTERNS)


def _install_hwpx_warning_filter() -> None:
    hwpx_logger = logging.getLogger("hwpx.opc.package")
    if not any(isinstance(f, _HwpxFallbackWarningFilter) for f in hwpx_logger.filters):
        hwpx_logger.addFilter(_HwpxFallbackWarningFilter())


def _to_hwpx_orientation(config_orientation: str) -> str:
    """Map app orientation to the HWPX ``pagePr@landscape`` enum.

    Hancom renders these enum names opposite to their English labels:
    config ``portrait`` must be written as ``WIDELY``, and config
    ``landscape`` must be written as ``PORTRAIT``.
    """
    return "PORTRAIT" if config_orientation == "landscape" else "WIDELY"


def _patch_hwpx_orientation(path: Path, orientation_val: str) -> None:
    """Post-save patch: ensure landscape attribute in section0.xml matches intended orientation.

    This guarantees the correct value regardless of which internal save path was used
    (python-hwpx or XML fallback), and regardless of any library-internal defaults.
    """
    import zipfile
    import io
    try:
        with zipfile.ZipFile(path, "r") as zf:
            sec_data = zf.read("Contents/section0.xml")
        # Patch the landscape attribute.
        target = f'landscape="{orientation_val}"'.encode()
        if re.search(rb'landscape="[^"]*"', sec_data):
            patched = re.sub(rb'landscape="[^"]*"', target, sec_data, count=1)
        else:
            # Attribute absent — inject into first pagePr tag.
            patched = re.sub(rb'(<[a-zA-Z:]*pagePr\b)', rb'\1 ' + target, sec_data, count=1)
        if patched == sec_data:
            return  # Nothing changed.
        # Rewrite the zip with the patched section.
        buf = io.BytesIO()
        with zipfile.ZipFile(path, "r") as src, zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as dst:
            for info in src.infolist():
                if info.filename == "Contents/section0.xml":
                    dst.writestr(info, patched)
                elif info.filename == "mimetype":
                    dst.writestr(info, src.read(info.filename), compress_type=zipfile.ZIP_STORED)
                else:
                    dst.writestr(info, src.read(info.filename))
        path.write_bytes(buf.getvalue())
    except Exception as e:
        logger.warning("orientation 패치 실패: %s", e)


def convert_md_to_hwpx(
    md_text: str,
    config: FullConfig,
    output_path: Optional[Path] = None,
    source_dir: Optional[Path] = None,
) -> Path:
    normalized = normalize_markdown(md_text)
    body_ast = parse_markdown(normalized)
    report_builder = ReportBuilder(config)
    full_ast = report_builder.build_report_ast(body_ast)
    output_path = output_path or Path("output.hwpx")
    builder = HwpxBuilder(config, source_dir=source_dir)
    builder.build(full_ast)
    builder.save(output_path)
    # Guarantee correct orientation regardless of which save path was used.
    paper = config.document_layout.paper_size
    orientation_val = _to_hwpx_orientation(paper.orientation)
    _patch_hwpx_orientation(output_path, orientation_val)
    return output_path

class HwpxBuilder:
    def __init__(self, config: FullConfig, source_dir: Optional[Path] = None):
        self.config = config
        self._items: list[dict] = []
        # 방안B: 통합 위계 상태
        self._effective_level: int = 0       # 현재 위계 단계 (1-based, 0=문서 루트)
        self._effective_heading_base: int = 0  # 마지막 실제 heading의 effective_level
        self._list_depth: int = 0             # 현재 리스트 중첩 깊이 (임시 컨텍스트용)
        self._counters: dict[int, int] = {}   # effective_level → 순서 카운터
        self._source_dir = source_dir
        self._hwpx_class = None
        _install_hwpx_warning_filter()
        try:
            from hwpx import HwpxDocument
            self._hwpx_class = HwpxDocument
        except ImportError:
            self._hwpx_class = None
        except Exception as e:
            logger.warning("hwpx 모듈 로드 실패, XML 폴백 사용: %s", e)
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
        style_ref_map: dict[str, tuple[str, str]] = {}
        table_fill_ref_map: dict[str, str] = {}

        def resolve_style_refs(
            style: CharStyle,
            align: str,
            outline_level: Optional[int] = None,
        ) -> tuple[str, str]:
            key = self._style_key(style, align, outline_level)
            if key not in style_ref_map:
                style_ref_map[key] = self._ensure_style_refs(doc, style, align, outline_level)
            return style_ref_map[key]

        def resolve_run_char_ref(base_style: CharStyle, bold: bool, italic: bool) -> str:
            """base_style에 bold/italic을 덮어쓴 CharStyle의 char_ref를 반환한다."""
            if bold == base_style.bold and italic == base_style.italic:
                _, char_ref = resolve_style_refs(base_style, base_style.align)
                return char_ref
            run_style = CharStyle(**base_style.model_dump())
            run_style.bold = bold
            run_style.italic = italic
            _, run_char_ref = resolve_style_refs(run_style, run_style.align)
            return run_char_ref

        # outline 스타일 ID 캐시 (style_name -> style_id_ref str)
        outline_style_id_cache: dict[str, str] = {}

        def resolve_outline_style_id(style_name: str) -> str:
            if style_name not in outline_style_id_cache:
                found = self._find_outline_style_id(doc, style_name)
                outline_style_id_cache[style_name] = found if found is not None else "0"
            return outline_style_id_cache[style_name]

        def add_text_paragraph(
            text: str,
            style: CharStyle,
            align: str = "left",
            outline_level: Optional[int] = None,
            runs: Optional[list[dict]] = None,
            outline_style: Optional[str] = None,
        ) -> None:
            nonlocal first_para_used
            para_ref, char_ref = resolve_style_refs(style, align, outline_level)
            # outline_style 지정 시 해당 스타일 ID 사용, 없으면 "0"
            style_id_ref = resolve_outline_style_id(outline_style) if outline_style else "0"
            if not first_para_used and first_para is not None:
                first_para.clear_text()
                first_para.para_pr_id_ref = para_ref
                first_para.style_id_ref = style_id_ref
                first_para.char_pr_id_ref = char_ref
                if runs:
                    for run in runs:
                        run_ref = resolve_run_char_ref(style, run["bold"], run["italic"])
                        first_para.add_run(run["text"], char_pr_id_ref=run_ref)
                elif text:
                    first_para.add_run(text, char_pr_id_ref=char_ref)
                first_para_used = True
                return
            if runs:
                para = doc.add_paragraph(
                    "",
                    para_pr_id_ref=para_ref,
                    style_id_ref=style_id_ref,
                    char_pr_id_ref=char_ref,
                    inherit_style=False,
                )
                for run in runs:
                    run_ref = resolve_run_char_ref(style, run["bold"], run["italic"])
                    para.add_run(run["text"], char_pr_id_ref=run_ref)
            else:
                doc.add_paragraph(
                    text,
                    para_pr_id_ref=para_ref,
                    style_id_ref=style_id_ref,
                    char_pr_id_ref=char_ref,
                    inherit_style=False,
                )

        for item in self._items:
            if item["type"] == "para":
                text = item.get("text") or ""
                item_runs: Optional[list[dict]] = item.get("runs")
                style = item.get("style", self.config.style.body)
                align = item.get("align", "left")
                outline_level = item.get("outline_level")
                item_outline_style: Optional[str] = item.get("outline_style")
                if item_runs:
                    # runs가 있으면 multiline 분리 없이 한 단락으로 처리
                    add_text_paragraph(text, style, align, outline_level, runs=item_runs, outline_style=item_outline_style)
                else:
                    lines = text.splitlines() or [text]
                    for line in lines:
                        add_text_paragraph(line, style, align, outline_level, outline_style=item_outline_style)

            elif item["type"] == "table":
                table_rows = item.get("rows")
                if not table_rows:
                    rows = item.get("data", [])
                    table_rows = [{"cells": row, "is_header": (idx == 0)} for idx, row in enumerate(rows)]
                if not table_rows:
                    continue
                row_count = len(table_rows)
                col_count = max(len(row.get("cells", [])) for row in table_rows)
                if col_count <= 0:
                    continue
                template = item.get("template") or self._get_active_table_template()
                table_width = self._resolve_table_width_hwp(template)
                table = doc.add_table(row_count, col_count, width=table_width)
                self._apply_table_layout(table, template, table_rows)

                table_border_style = (
                    template.outer_border_style if template and template.outer_border_style is not None
                    else (template.border_style if template else None)
                )
                cell_border_style = (
                    template.inner_border_style if template and template.inner_border_style is not None
                    else (template.border_style if template else None)
                )

                hide_sides = bool(template and template.hide_outer_side_borders)
                table_border_ref = self._resolve_table_border_fill_ref(
                    doc,
                    table_fill_ref_map,
                    border_style=table_border_style,
                    background_color=None,
                    bottom_override=None,
                    hide_sides=hide_sides,
                )
                table.element.set("borderFillIDRef", table_border_ref)

                header_style = self._table_text_style(is_header=True, template=template)
                body_style = self._table_text_style(is_header=False, template=template)

                header_cell_fill_ref = self._resolve_table_border_fill_ref(
                    doc,
                    table_fill_ref_map,
                    border_style=cell_border_style,
                    background_color=template.header_style.background_color if template else None,
                    bottom_override=template.header_style.border_bottom if template else None,
                )
                body_cell_fill_ref = self._resolve_table_border_fill_ref(
                    doc,
                    table_fill_ref_map,
                    border_style=cell_border_style,
                    background_color=template.body_style.background_color if template else None,
                    bottom_override=None,
                )
                alt_cell_fill_ref = None
                if template and template.alternate_row_color:
                    alt_cell_fill_ref = self._resolve_table_border_fill_ref(
                        doc,
                        table_fill_ref_map,
                        border_style=cell_border_style,
                        background_color=template.alternate_row_color,
                        bottom_override=None,
                    )

                body_row_idx = 0
                for r_idx, row in enumerate(table_rows):
                    cell_values = row.get("cells", [])
                    is_header = bool(row.get("is_header", False))
                    row_style = header_style if is_header else body_style
                    para_ref, char_ref = resolve_style_refs(row_style, row_style.align, None)
                    use_alt_row = False
                    if not is_header and alt_cell_fill_ref is not None:
                        use_alt_row = (body_row_idx % 2 == 1)
                    current_fill_ref = (
                        header_cell_fill_ref
                        if is_header
                        else (alt_cell_fill_ref if use_alt_row else body_cell_fill_ref)
                    )

                    for c_idx in range(col_count):
                        cell_text = cell_values[c_idx] if c_idx < len(cell_values) else ""
                        table.set_cell_text(r_idx, c_idx, cell_text)
                        cell = table.cell(r_idx, c_idx)
                        cell.element.set("borderFillIDRef", current_fill_ref)
                        # set_cell_text() internally sets dirty="1" which causes
                        # HWP renderer to reset borderFillIDRef at open time.
                        # Reset to dirty="0" so our borderFillIDRef is preserved.
                        cell.element.set("dirty", "0")
                        for para in cell.paragraphs:
                            para.para_pr_id_ref = para_ref
                            para.style_id_ref = "0"
                            para.char_pr_id_ref = char_ref
                    if not is_header:
                        body_row_idx += 1

            elif item["type"] == "image":
                image_data = item.get("data")
                image_ext = str(item.get("ext", "png")).lower().lstrip(".")
                image_label = item.get("alt", "") or item.get("source", "") or item.get("path", "image")
                if isinstance(image_data, (bytes, bytearray)):
                    try:
                        doc.add_image(bytes(image_data), image_ext or "png")
                        add_text_paragraph(
                            f"[image] {image_label}".strip(),
                            self.config.style.body,
                            "left",
                        )
                    except Exception as e:
                        logger.warning("이미지 삽입 실패 (%s): %s", image_label, e)
                        add_text_paragraph(f"[image] {image_label}", self.config.style.body, "left")
                    continue

                img_path_raw = item.get("path")
                if not img_path_raw:
                    continue
                img_path = Path(img_path_raw)
                if not img_path.exists():
                    continue
                ext = img_path.suffix.lstrip(".").lower() or "png"
                if ext == "jpg":
                    ext = "jpeg"
                try:
                    doc.add_image(img_path.read_bytes(), ext)
                    add_text_paragraph(
                        f"[image] {item.get('alt', '')}".strip(),
                        self.config.style.body,
                        "left",
                    )
                except Exception as e:
                    logger.warning("이미지 파일 삽입 실패 (%s): %s", img_path.name, e)
                    add_text_paragraph(f"[image] {img_path.name}", self.config.style.body, "left")

        self._apply_document_layout(doc)

        # 한글 개요번호 자동 적용 방지: header의 모든 paraPr OUTLINE → NONE 강제 패치
        self._strip_outline_from_header(doc)

        if not first_para_used and first_para is not None:
            first_para.clear_text()

        doc.save_to_path(str(path))

    @staticmethod
    def _style_key(style: CharStyle, align: str, outline_level: Optional[int] = None) -> str:
        return f"{style.model_dump_json()}::{align}::outline={outline_level if outline_level is not None else 'none'}"

    def _ensure_style_refs(
        self,
        doc,
        style: CharStyle,
        align: str,
        outline_level: Optional[int] = None,
    ) -> tuple[str, str]:
        header = doc.headers[0]
        font_id = self._ensure_font_id(header.element, style.font_name)
        char_ref = self._ensure_char_property(header, style, font_id)
        para_ref = self._ensure_para_property(header.element, style, align, outline_level)
        header.mark_dirty()
        return para_ref, char_ref

    def _apply_document_layout(self, doc) -> None:
        layout = self.config.document_layout
        paper = layout.paper_size
        margins = layout.margins

        orientation = _to_hwpx_orientation(paper.orientation)
        width_hwp = self._mm_to_hwp(paper.width_mm)
        height_hwp = self._mm_to_hwp(paper.height_mm)

        for section in doc.sections:
            # 개요번호 자동 적용 방지: outlineShapeIDRef를 0으로 설정
            ns_p = "http://www.hancom.co.kr/hwpml/2011/paragraph"
            sec_pr = section.element.find(f".//{{{ns_p}}}secPr")
            if sec_pr is not None:
                sec_pr.set("outlineShapeIDRef", "0")

            props = section.properties
            props.set_page_size(
                width=width_hwp,
                height=height_hwp,
                orientation=orientation,
                gutter_type="LEFT_ONLY",
            )
            props.set_page_margins(
                left=self._mm_to_hwp(margins.left),
                right=self._mm_to_hwp(margins.right),
                top=self._mm_to_hwp(margins.top),
                bottom=self._mm_to_hwp(margins.bottom),
                header=self._mm_to_hwp(margins.header),
                footer=self._mm_to_hwp(margins.footer),
                gutter=self._mm_to_hwp(margins.gutter),
            )

            if layout.header.enabled:
                props.set_header_text(layout.header.text or "", page_type="BOTH")
            else:
                props.remove_header(page_type="BOTH")

            if layout.footer.enabled:
                props.set_footer_text(layout.footer.text or "", page_type="BOTH")
            else:
                props.remove_footer(page_type="BOTH")

    @staticmethod
    def _strip_outline_from_header(doc) -> None:
        """header의 모든 paraPr heading type=OUTLINE → NONE, numbering paraHead 제거.
        한글이 파일 열 때 개요번호를 자동 적용하는 것을 방지한다."""
        ns_h = "http://www.hancom.co.kr/hwpml/2011/head"
        for header in doc.headers:
            elem = header.element
            # 1) 모든 paraPr의 heading을 NONE으로
            for heading in elem.findall(f".//{{{ns_h}}}heading"):
                if heading.get("type") == "OUTLINE":
                    heading.set("type", "NONE")
                    heading.set("level", "0")
            # 2) numbering의 paraHead 제거 (개요번호 형식 정의 삭제)
            for numbering in elem.findall(f".//{{{ns_h}}}numbering"):
                for ph in numbering.findall(f"{{{ns_h}}}paraHead"):
                    numbering.remove(ph)
            header.mark_dirty()

    @staticmethod
    def _set_lang_attrs(node, value: str) -> None:
        for lang in ("hangul", "latin", "hanja", "japanese", "other", "symbol", "user"):
            node.set(lang, value)

    @staticmethod
    def _ensure_child(parent, tag: str):
        child = parent.find(tag)
        if child is None:
            child = etree.SubElement(parent, tag)
        return child

    def _ensure_font_id(self, header_element, font_name: str) -> str:
        ns_h = "http://www.hancom.co.kr/hwpml/2011/head"
        if not font_name:
            return "1"

        fontfaces = header_element.find(f".//{{{ns_h}}}fontfaces")
        if fontfaces is None:
            ref_list = header_element.find(f".//{{{ns_h}}}refList")
            if ref_list is None:
                ref_list = etree.SubElement(header_element, f"{{{ns_h}}}refList")
            fontfaces = etree.SubElement(ref_list, f"{{{ns_h}}}fontfaces", itemCnt="0")

        fontface_nodes = fontfaces.findall(f"{{{ns_h}}}fontface")
        if not fontface_nodes:
            return "1"

        candidate_ids: set[str] = set()
        for face_node in fontface_nodes:
            for font in face_node.findall(f"{{{ns_h}}}font"):
                if font.get("face") == font_name and font.get("id"):
                    candidate_ids.add(font.get("id"))

        for candidate in sorted(candidate_ids, key=lambda x: int(x) if x.isdigit() else 10_000):
            matches_all = True
            for face_node in fontface_nodes:
                target = face_node.find(f"{{{ns_h}}}font[@id='{candidate}']")
                if target is None or target.get("face") != font_name:
                    matches_all = False
                    break
            if matches_all:
                return candidate

        all_ids: list[int] = []
        for face_node in fontface_nodes:
            for font in face_node.findall(f"{{{ns_h}}}font"):
                value = font.get("id")
                if value and value.isdigit():
                    all_ids.append(int(value))
        new_id = str(max(all_ids) + 1 if all_ids else 0)

        for face_node in fontface_nodes:
            source = None
            for font in face_node.findall(f"{{{ns_h}}}font"):
                if font.get("face") == font_name:
                    source = font
                    break
            if source is None:
                source = face_node.find(f"{{{ns_h}}}font")
            if source is None:
                source = etree.Element(f"{{{ns_h}}}font")
                source.set("type", "TTF")
                source.set("isEmbedded", "0")
            new_font = deepcopy(source)
            new_font.set("id", new_id)
            new_font.set("face", font_name)
            face_node.append(new_font)
            face_node.set("fontCnt", str(len(face_node.findall(f"{{{ns_h}}}font"))))

        fontfaces.set("itemCnt", str(len(fontface_nodes)))
        return new_id

    def _ensure_char_property(self, header, style: CharStyle, font_id: str) -> str:
        ns_h = "http://www.hancom.co.kr/hwpml/2011/head"

        def modifier(char_pr) -> None:
            char_pr.set("height", str(int(style.font_size * 100)))
            char_pr.set("textColor", style.color)

            font_ref = self._ensure_child(char_pr, f"{{{ns_h}}}fontRef")
            self._set_lang_attrs(font_ref, font_id)

            ratio = self._ensure_child(char_pr, f"{{{ns_h}}}ratio")
            self._set_lang_attrs(ratio, str(int(style.char_width)))

            spacing = self._ensure_child(char_pr, f"{{{ns_h}}}spacing")
            self._set_lang_attrs(spacing, str(int(style.letter_spacing)))

            for node in list(char_pr.findall(f"{{{ns_h}}}bold")):
                char_pr.remove(node)
            for node in list(char_pr.findall(f"{{{ns_h}}}italic")):
                char_pr.remove(node)

            if style.bold:
                etree.SubElement(char_pr, f"{{{ns_h}}}bold")
            if style.italic:
                etree.SubElement(char_pr, f"{{{ns_h}}}italic")

            underline = self._ensure_child(char_pr, f"{{{ns_h}}}underline")
            underline.set("type", "SOLID" if style.underline else "NONE")
            underline.set("shape", underline.get("shape", "SOLID"))
            underline.set("color", underline.get("color", style.color))

        element = header.ensure_char_property(modifier=modifier, base_char_pr_id="0")
        return element.get("id", "0")

    def _ensure_para_property(
        self,
        header_element,
        style: CharStyle,
        align: str,
        outline_level: Optional[int] = None,
    ) -> str:
        ns_h = "http://www.hancom.co.kr/hwpml/2011/head"
        ns_c = "http://www.hancom.co.kr/hwpml/2011/core"
        ns_p = "http://www.hancom.co.kr/hwpml/2011/paragraph"

        para_props = header_element.find(f".//{{{ns_h}}}paraProperties")
        if para_props is None:
            ref_list = header_element.find(f".//{{{ns_h}}}refList")
            if ref_list is None:
                ref_list = etree.SubElement(header_element, f"{{{ns_h}}}refList")
            para_props = etree.SubElement(ref_list, f"{{{ns_h}}}paraProperties", itemCnt="0")

        ids = [
            int(v)
            for p in para_props.findall(f"{{{ns_h}}}paraPr")
            if (v := p.get("id")) and v.isdigit()
        ]
        new_id = str(max(ids) + 1 if ids else 0)

        base = para_props.find(f"{{{ns_h}}}paraPr[@id='0']")
        if base is None:
            base = para_props.find(f"{{{ns_h}}}paraPr")
        if base is None:
            base = etree.Element(f"{{{ns_h}}}paraPr")
        para_pr = deepcopy(base)
        para_pr.set("id", new_id)

        align_node = self._ensure_child(para_pr, f"{{{ns_h}}}align")
        align_node.set("horizontal", {"left": "LEFT", "center": "CENTER", "right": "RIGHT", "justify": "JUSTIFY"}.get(align, "LEFT"))
        align_node.set("vertical", align_node.get("vertical", "BASELINE"))

        heading_node = self._ensure_child(para_pr, f"{{{ns_h}}}heading")
        if outline_level is not None:
            level = max(0, min(6, int(outline_level)))
            heading_node.set("type", "OUTLINE")
            heading_node.set("level", str(level))
        else:
            heading_node.set("type", "NONE")
            heading_node.set("level", "0")
        heading_node.set("idRef", "0")

        switch = self._ensure_child(para_pr, f"{{{ns_p}}}switch")
        case = switch.find(f"{{{ns_p}}}case")
        if case is None:
            case = etree.SubElement(
                switch,
                f"{{{ns_p}}}case",
                {f"{{{ns_p}}}required-namespace": "http://www.hancom.co.kr/hwpml/2016/HwpUnitChar"},
            )
        default = switch.find(f"{{{ns_p}}}default")
        if default is None:
            default = etree.SubElement(switch, f"{{{ns_p}}}default")

        left_hwp = int(style.left_indent * 283)
        intent_hwp = int(style.first_line_indent * 283)
        prev_hwp = int(style.space_before * 100)
        next_hwp = int(style.space_after * 100)

        for scope in (case, default):
            margin = self._ensure_child(scope, f"{{{ns_h}}}margin")
            for name, value in (
                ("intent", str(intent_hwp)),
                ("left", str(left_hwp)),
                ("right", "0"),
                ("prev", str(prev_hwp)),
                ("next", str(next_hwp)),
            ):
                node = margin.find(f"{{{ns_c}}}{name}")
                if node is None:
                    node = etree.SubElement(margin, f"{{{ns_c}}}{name}")
                node.set("value", value)
                node.set("unit", "HWPUNIT")

            line_spacing = self._ensure_child(scope, f"{{{ns_h}}}lineSpacing")
            line_spacing.set("type", "PERCENT")
            line_spacing.set("value", str(int(style.line_spacing)))
            line_spacing.set("unit", "HWPUNIT")

        para_props.append(para_pr)
        para_props.set("itemCnt", str(len(para_props.findall(f"{{{ns_h}}}paraPr"))))
        return new_id

    def _get_active_table_template(self) -> TableStyle:
        templates = self.config.table_templates.templates
        default_name = self.config.table_templates.default_template
        if default_name in templates:
            return templates[default_name]
        if templates:
            return next(iter(templates.values()))
        return TableStyle(name="default")

    def _resolve_table_width_hwp(self, template: Optional[TableStyle]) -> Optional[int]:
        if template is None:
            return None
        layout = self.config.document_layout
        paper = layout.paper_size
        page_width_mm = paper.height_mm if paper.orientation == "landscape" else paper.width_mm
        content_width_mm = page_width_mm - layout.margins.left - layout.margins.right - layout.margins.gutter
        if content_width_mm <= 0:
            return None

        if not template.fit_to_column:
            if template.fixed_width_mm is None:
                return None
            fixed_width = min(float(template.fixed_width_mm), content_width_mm)
            return int(max(1.0, fixed_width) * 283.465)

        width_ratio = max(30, min(100, int(template.width_percent)))
        return int(content_width_mm * 283.465 * (width_ratio / 100.0))

    def _apply_table_layout(self, table, template: Optional[TableStyle], table_rows: list[dict]) -> None:
        if template is None:
            return

        ns_p = "http://www.hancom.co.kr/hwpml/2011/paragraph"
        align_map = {"left": "LEFT", "center": "CENTER", "right": "RIGHT"}
        valign_map = {"top": "TOP", "center": "CENTER", "bottom": "BOTTOM"}

        table_element = table.element

        # ── 표 수준 속성 ──────────────────────────────────────────────
        pos = table_element.find(f"{{{ns_p}}}pos")
        if pos is not None:
            pos.set("horzAlign", align_map.get(template.table_align, "LEFT"))
            # 글자처럼 취급 (treatAsChar=1이면 인라인, 0이면 플로팅)
            pos.set("treatAsChar", "1" if template.treat_as_char else "0")

        # 페이지 분할 방식: CELL=셀 단위, PAGE=페이지 단위
        table_element.set("pageBreak", "CELL" if template.page_break_by_cell else "PAGE")
        # 헤더 행 반복
        table_element.set("repeatHeader", "1" if template.repeat_header else "0")

        padding_hwp = self._mm_to_hwp(template.cell_padding_mm)
        tr_nodes = table_element.findall(f"{{{ns_p}}}tr")

        for row_idx, tr in enumerate(tr_nodes):
            row_info = table_rows[row_idx] if row_idx < len(table_rows) else {}
            is_header = bool(row_info.get("is_header", False))
            row_height_mm = template.header_row_height_mm if is_header else template.body_row_height_mm
            vertical_align = (
                template.header_style.vertical_align
                if is_header
                else template.body_style.vertical_align
            )
            vert_value = valign_map.get(vertical_align, "CENTER")

            # 헤더 행: header 속성 설정
            if is_header:
                for tc in tr.findall(f"{{{ns_p}}}tc"):
                    tc.set("header", "1")

            for tc in tr.findall(f"{{{ns_p}}}tc"):
                if padding_hwp > 0:
                    tc.set("hasMargin", "1")
                    cell_margin = tc.find(f"{{{ns_p}}}cellMargin")
                    if cell_margin is None:
                        cell_margin = etree.SubElement(tc, f"{{{ns_p}}}cellMargin")
                    pad = str(padding_hwp)
                    cell_margin.set("left", pad)
                    cell_margin.set("right", pad)
                    cell_margin.set("top", pad)
                    cell_margin.set("bottom", pad)

                if row_height_mm is not None:
                    cell_size = tc.find(f"{{{ns_p}}}cellSz")
                    if cell_size is not None:
                        cell_size.set("height", str(self._mm_to_hwp(row_height_mm)))

                sub_list = tc.find(f"{{{ns_p}}}subList")
                if sub_list is not None:
                    sub_list.set("vertAlign", vert_value)
                    # 셀 텍스트 한 줄 표현: lineWrap=KEEP_WORD_WRAP(줄바꿈 허용) vs BREAK(강제 줄바꿈)
                    # 한 줄 고정 시 NO_WRAP 사용
                    if template.cell_single_line:
                        sub_list.set("lineWrap", "NO_WRAP")
                    else:
                        sub_list.set("lineWrap", "BREAK")

    def _table_text_style(self, is_header: bool, template: Optional[TableStyle]) -> CharStyle:
        base = self.config.style.table_header if is_header else self.config.style.table_body
        style = CharStyle(**base.model_dump())
        if template is None:
            return style
        cell_style = template.header_style if is_header else template.body_style
        style.color = cell_style.font_color
        style.bold = cell_style.bold
        style.align = cell_style.align
        return style

    def _resolve_table_border_fill_ref(
        self,
        doc,
        cache: dict[str, str],
        border_style: Optional[BorderStyle],
        background_color: Optional[str],
        bottom_override: Optional[BorderStyle],
        hide_sides: bool = False,
    ) -> str:
        key = "|".join(
            [
                self._border_style_key(border_style),
                self._normalize_hex_color(background_color) or "none",
                self._border_style_key(bottom_override),
                "hide_sides" if hide_sides else "",
            ]
        )
        if key not in cache:
            cache[key] = self._ensure_table_border_fill(
                doc, border_style, background_color, bottom_override, hide_sides=hide_sides
            )
        return cache[key]

    @staticmethod
    def _border_style_key(style: Optional[BorderStyle]) -> str:
        if style is None:
            return "none"
        return f"{style.type}:{float(style.width):.3f}:{style.color.upper()}"

    @staticmethod
    def _normalize_hex_color(color: Optional[str]) -> Optional[str]:
        if color is None:
            return None
        normalized = color.strip()
        if not normalized:
            return None
        if normalized.lower() in {"transparent", "none"}:
            return None
        if re.match(r"^#[0-9A-Fa-f]{6}$", normalized):
            return normalized.upper()
        return "#000000"

    @staticmethod
    def _pt_to_mm(width_pt: float) -> str:
        mm = max(0.01, float(width_pt) * 0.352778)
        return f"{mm:.2f} mm"

    @staticmethod
    def _mm_to_hwp(mm: float) -> int:
        return int(round(max(0.0, float(mm)) * 283.465))

    @staticmethod
    def _border_type_to_hwpx(border_type: str) -> str:
        mapping = {
            "solid": "SOLID",
            "dashed": "DASH",
            "dotted": "DOT",
            "double": "SOLID",
            "none": "NONE",
        }
        return mapping.get((border_type or "solid").lower(), "SOLID")

    def _ensure_table_border_fill(
        self,
        doc,
        border_style: Optional[BorderStyle],
        background_color: Optional[str],
        bottom_override: Optional[BorderStyle] = None,
        hide_sides: bool = False,
    ) -> str:
        ns_h = "http://www.hancom.co.kr/hwpml/2011/head"
        ns_c = "http://www.hancom.co.kr/hwpml/2011/core"
        header_element = doc.headers[0].element

        ref_list = header_element.find(f".//{{{ns_h}}}refList")
        if ref_list is None:
            ref_list = etree.SubElement(header_element, f"{{{ns_h}}}refList")
        border_fills = ref_list.find(f"{{{ns_h}}}borderFills")
        if border_fills is None:
            border_fills = etree.SubElement(ref_list, f"{{{ns_h}}}borderFills", itemCnt="0")

        existing_ids: list[int] = []
        for node in border_fills.findall(f"{{{ns_h}}}borderFill"):
            id_text = node.get("id")
            if id_text and id_text.isdigit():
                existing_ids.append(int(id_text))
        new_id = str(max(existing_ids) + 1 if existing_ids else 0)

        def border_values(style: Optional[BorderStyle]) -> tuple[str, str, str]:
            if style is None:
                return "SOLID", "0.12 mm", "#000000"
            line_type = self._border_type_to_hwpx(style.type)
            if line_type == "NONE":
                return "NONE", "0.1 mm", self._normalize_hex_color(style.color) or "#000000"
            return line_type, self._pt_to_mm(style.width), self._normalize_hex_color(style.color) or "#000000"

        none_border = ("NONE", "0.1 mm", "#000000")
        left_type, left_width, left_color = none_border if hide_sides else border_values(border_style)
        right_type, right_width, right_color = none_border if hide_sides else border_values(border_style)
        top_type, top_width, top_color = border_values(border_style)
        bottom_type, bottom_width, bottom_color = border_values(bottom_override or border_style)

        border_fill = etree.SubElement(
            border_fills,
            f"{{{ns_h}}}borderFill",
            id=new_id,
            threeD="0",
            shadow="0",
            centerLine="NONE",
            breakCellSeparateLine="0",
        )
        etree.SubElement(border_fill, f"{{{ns_h}}}slash", type="NONE", Crooked="0", isCounter="0")
        etree.SubElement(border_fill, f"{{{ns_h}}}backSlash", type="NONE", Crooked="0", isCounter="0")
        etree.SubElement(border_fill, f"{{{ns_h}}}leftBorder", type=left_type, width=left_width, color=left_color)
        etree.SubElement(border_fill, f"{{{ns_h}}}rightBorder", type=right_type, width=right_width, color=right_color)
        etree.SubElement(border_fill, f"{{{ns_h}}}topBorder", type=top_type, width=top_width, color=top_color)
        etree.SubElement(border_fill, f"{{{ns_h}}}bottomBorder", type=bottom_type, width=bottom_width, color=bottom_color)
        etree.SubElement(border_fill, f"{{{ns_h}}}diagonal", type="NONE", width="0.1 mm", color="#000000")

        face_color = self._normalize_hex_color(background_color)
        if face_color is not None:
            fill_brush = etree.SubElement(border_fill, f"{{{ns_c}}}fillBrush")
            etree.SubElement(fill_brush, f"{{{ns_c}}}winBrush", faceColor=face_color, hatchColor="#999999", alpha="0")

        border_fills.set("itemCnt", str(len(border_fills.findall(f"{{{ns_h}}}borderFill"))))
        doc.headers[0].mark_dirty()
        return new_id

    def _style_with_hanging_by_level(self, base_style: CharStyle, level: int, text: str = "") -> CharStyle:
        style = CharStyle(**base_style.model_dump())
        # 내어쓰기(hanging indent)는 paragraph 모드에서만 적용 — space 모드에서는 공백 문자가 들여쓰기를 담당
        if self._indent_mode() != "paragraph" or not bool(self._level_indent_value(level, "apply_hanging_indent")):
            style.first_line_indent = 0
            return style

        step_mm = max(0.0, float(self._level_indent_value(level, "per_level_mm")))
        prefix_mm = self._estimated_hanging_prefix_width_mm(style, text)
        total_hanging_mm = step_mm + prefix_mm
        if total_hanging_mm <= 0.0:
            style.first_line_indent = 0
            return style

        style.left_indent = min(50.0, max(0.0, float(style.left_indent) + total_hanging_mm))
        style.first_line_indent = max(-50.0, min(50.0, -total_hanging_mm))
        return style

    def _estimated_hanging_prefix_width_mm(self, style: CharStyle, text: str) -> float:
        prefix = self._extract_hanging_prefix(text)
        if not prefix:
            return 0.0

        half_em_mm = self._estimated_one_space_width_mm(style)
        units = sum(self._char_half_em_units(ch) for ch in prefix)
        return units * half_em_mm

    def _estimated_leading_space_width_mm(self, style: CharStyle, level: int) -> float:
        if level <= 0:
            return 0.0
        indent_str = self._indent_spaces(level)
        total_spaces = len(indent_str)
        if total_spaces <= 0:
            return 0.0
        one_space_mm = self._estimated_one_space_width_mm(style)
        return total_spaces * one_space_mm

    @staticmethod
    def _estimated_one_space_width_mm(style: CharStyle) -> float:
        # Approximate one ASCII space width as 0.5em in current font metrics.
        em_mm = max(0.0, float(style.font_size)) * 0.352778
        width_ratio = max(0.1, float(style.char_width) / 100.0)
        return max(0.2, em_mm * width_ratio * 0.5)

    @staticmethod
    def _char_half_em_units(ch: str) -> float:
        if ch in {"", "\ufeff", "\u200b"}:
            return 0.0
        if ch == "\t":
            return 4.0
        if ch.isspace():
            return 1.0
        if unicodedata.east_asian_width(ch) in {"W", "F"}:
            return 2.0
        if not ch.isascii() and unicodedata.east_asian_width(ch) == "A":
            return 2.0
        if ch.isalnum() or unicodedata.category(ch).startswith("P"):
            return 1.0
        return 1.5

    def _process_node(self, node: AstNode) -> None:
        match node:
            case Heading(): self._process_heading(node)
            case Paragraph(): self._process_paragraph(node)
            case CodeBlock(): self._process_code_block(node)
            case BlockQuote(): self._process_blockquote(node)
            case OrderedList(): self._process_ordered_list_routed(node)
            case UnorderedList(): self._process_unordered_list_routed(node)
            case Table(): self._process_table(node)
            case Image(): self._process_image(node)
            case HorizontalRule(): self._process_hr()
            case _:
                for child in node.children: self._process_node(child)

    def _process_heading(self, node: Heading) -> None:
        """Heading 처리 — 방안B: effective_level 통합 상태로 관리.

        • H{n}이 body_start 미만: 실제 heading → effective_level = n
        • H{n}이 body_start 이상: 본문 위계 → effective_level = effective_heading_base + (n - body_start + 1)
        카운터: effective_level 변경 시 더 깊은 레벨 리셋, 같은 레벨 증가.
        """
        level = node.level
        body_start = self.config.numbering.body_level_start
        _MM_TO_PT = 2.835
        numbering_mode = self._numbering_mode()
        use_para_indent = self._indent_mode() == "paragraph"
        raw_text = self._extract_text(node).strip()

        is_body_heading = body_start is not None and level >= body_start

        if not is_body_heading:
            # ── 실제 heading 처리 ──────────────────────────────────────────
            eff = level
            self._effective_level = eff
            self._effective_heading_base = eff
            # 더 깊은 카운터 리셋
            for k in [k for k in self._counters if k > eff]:
                del self._counters[k]

            base_style = CharStyle(
                **getattr(self.config.style, f"heading{level}", self.config.style.body).model_dump()
            )
            level_idx = min(eff, len(self.config.numbering.levels)) - 1
            if 0 <= level_idx < len(self.config.numbering.levels):
                num_lv = self.config.numbering.levels[level_idx]
                base_style.space_before = num_lv.space_before_mm * _MM_TO_PT
                base_style.space_after = num_lv.space_after_mm * _MM_TO_PT
            else:
                num_lv = None

            if use_para_indent:
                base_style.left_indent = self._indent_mm(eff - 1)
            else:
                base_style.left_indent = 0.0

            indent_spaces = "" if use_para_indent else self._indent_spaces_for(eff - 1)

            if numbering_mode == "outline":
                raw_text_clean = self._strip_hierarchy_like_prefix(raw_text)
                self._add_paragraph(raw_text_clean, base_style, outline_style=f"개요 {level}")
                return

            if numbering_mode == "auto":
                text = self._strip_hierarchy_like_prefix(raw_text)
                if self._use_business_hierarchy_prefixes():
                    prefix = self._business_heading_prefix(level)
                    if prefix:
                        sep = self._numbering_text_separator(base_style, eff)
                        text = f"{indent_spaces}{prefix}{sep}{text}" if text else f"{indent_spaces}{prefix}"
                    else:
                        text = f"{indent_spaces}{text}"
                else:
                    self._counters[eff] = self._counters.get(eff, 0) + 1
                    if num_lv is not None:
                        prefix = format_number(self._counters[eff], num_lv.format)
                        sep = self._numbering_text_separator(base_style, eff)
                        text = f"{indent_spaces}{prefix}{sep}{text}"
                    else:
                        text = f"{indent_spaces}{text}"
            else:
                text = f"{indent_spaces}{raw_text}"

            toc = self.config.toc
            outline_level = level if (toc.enabled and level <= toc.max_depth) else None
            self._add_paragraph(text, base_style, outline_level=outline_level)

        else:
            # ── 본문 위계 heading 처리 ─────────────────────────────────────
            eff = self._effective_heading_base + (level - body_start + 1)
            self._effective_level = eff
            # 더 깊은 카운터 리셋
            for k in [k for k in self._counters if k > eff]:
                del self._counters[k]

            level_idx = min(eff, len(self.config.numbering.levels)) - 1
            if 0 <= level_idx < len(self.config.numbering.levels):
                num_lv = self.config.numbering.levels[level_idx]
            else:
                num_lv = self.config.numbering.levels[-1] if self.config.numbering.levels else None

            body_style = self._body_style_for_eff(eff)
            if num_lv is not None:
                body_style.space_before = num_lv.space_before_mm * _MM_TO_PT
                body_style.space_after = num_lv.space_after_mm * _MM_TO_PT

            indent_spaces = "" if use_para_indent else self._indent_spaces_for(eff - 1)

            if numbering_mode == "auto":
                text = self._strip_hierarchy_like_prefix(raw_text)
                if self._use_business_hierarchy_prefixes():
                    prefix = self._business_heading_prefix(level)
                    sep = self._numbering_text_separator(body_style, eff)
                    final_text = f"{indent_spaces}{prefix}{sep}{text}" if prefix else f"{indent_spaces}{text}"
                else:
                    self._counters[eff] = self._counters.get(eff, 0) + 1
                    if num_lv is not None:
                        prefix = format_number(self._counters[eff], num_lv.format)
                        sep = self._numbering_text_separator(body_style, eff)
                        final_text = f"{indent_spaces}{prefix}{sep}{text}"
                    else:
                        final_text = f"{indent_spaces}{text}"
            elif numbering_mode == "outline":
                text = self._strip_hierarchy_like_prefix(raw_text)
                final_text = f"{indent_spaces}{text}"
            else:
                final_text = f"{indent_spaces}{raw_text}"

            if use_para_indent:
                body_style.left_indent = self._indent_mm(eff - 1)

            self._add_paragraph(final_text, body_style)

    def _process_paragraph(self, node: Paragraph) -> None:
        use_para_indent = self._indent_mode() == "paragraph"
        if use_para_indent:
            indent_spaces = ""
        else:
            indent_spaces = self._indent_spaces(self._heading_level)
        base_style = self.config.style.body

        pending_nodes: list[AstNode] = []

        def flush_nodes() -> None:
            if not pending_nodes:
                return
            all_runs: list[tuple[str, bool, bool]] = []
            for n in pending_nodes:
                self._collect_runs(n, False, False, all_runs)
            text = "".join(t for t, _, _ in all_runs).strip()
            if not text:
                pending_nodes.clear()
                return
            final_text = f"{indent_spaces}{text}"
            style = self._style_with_hanging_by_level(base_style, self._heading_level, final_text)
            if use_para_indent:
                style.left_indent = self._list_left_indent_mm(self._heading_level)
            runs_dicts: list[dict] = []
            if indent_spaces:
                runs_dicts.append({"text": indent_spaces, "bold": False, "italic": False})
            for t, b, i in all_runs:
                if t:
                    runs_dicts.append({"text": t, "bold": b, "italic": i})
            if self._runs_are_plain(all_runs):
                runs_dicts = []
            self._add_paragraph(final_text, style, runs=runs_dicts if runs_dicts else None)
            pending_nodes.clear()

        for child in node.children:
            if isinstance(child, Image):
                flush_nodes()
                self._process_image(child)
                continue
            pending_nodes.append(child)

        flush_nodes()

    def _process_code_block(self, node: CodeBlock) -> None:
        indent_spaces = self._indent_spaces(self._heading_level)
        base_style = self.config.style.code_block
        for line in node.content.rstrip().split("\n"):
            final_text = f"{indent_spaces}{line}"
            style = self._style_with_hanging_by_level(base_style, self._heading_level, final_text)
            self._add_paragraph(final_text, style)

    def _process_blockquote(self, node: BlockQuote) -> None:
        text = self._extract_text(node).strip()
        indent_spaces = self._indent_spaces(self._heading_level)
        final_text = f"{indent_spaces}{text}"
        style = self._style_with_hanging_by_level(self.config.style.blockquote, self._heading_level, final_text)
        self._add_paragraph(final_text, style)

    def _get_list_type(self) -> str:
        """현재 depth의 NumberingLevel.list_type 반환 (auto/ol/ul)."""
        level_idx = min(self._list_depth + 1, len(self.config.numbering.levels)) - 1
        return self.config.numbering.levels[level_idx].list_type

    def _process_ordered_list_routed(self, node: OrderedList) -> None:
        """list_type에 따라 OL을 OL 또는 UL 경로로 강제 라우팅."""
        self._list_depth += 1
        list_type = self._get_list_type()
        self._list_depth -= 1
        if list_type == "ul":
            # OL 소스를 UL로 강제 — UnorderedList처럼 처리
            fake_ul = UnorderedList(children=node.children)
            self._process_unordered_list(fake_ul)
        else:
            self._process_ordered_list(node)

    def _process_unordered_list_routed(self, node: UnorderedList) -> None:
        """list_type에 따라 UL을 UL 또는 OL 경로로 강제 라우팅."""
        self._list_depth += 1
        list_type = self._get_list_type()
        self._list_depth -= 1
        if list_type == "ol":
            # UL 소스를 OL로 강제 — OrderedList처럼 처리
            fake_ol = OrderedList(start=1, marker=".", children=node.children)
            self._process_ordered_list(fake_ol)
        else:
            self._process_unordered_list(node)

    def _process_ordered_list(self, node: OrderedList) -> None:
        self._list_depth += 1
        level_idx = min(self._list_depth, len(self.config.numbering.levels)) - 1
        num_level = self.config.numbering.levels[level_idx]
        numbering_mode = self._numbering_mode()
        use_para_indent = self._indent_mode() == "paragraph"
        body_style = self._body_style_for_depth(self._list_depth)
        _MM_TO_PT = 2.835
        body_style.space_before = num_level.space_before_mm * _MM_TO_PT
        body_style.space_after = num_level.space_after_mm * _MM_TO_PT
        for i, child in enumerate(node.children, start=node.start):
            if isinstance(child, ListItem):
                indent_level = self._heading_level + self._list_depth
                if use_para_indent:
                    indent_spaces = ""
                else:
                    indent_spaces = self._indent_spaces(indent_level)
                plain_text = self._extract_list_item_text(child)
                if plain_text:
                    if numbering_mode == "auto":
                        clean_text = self._strip_hierarchy_like_prefix(plain_text)
                        number_prefix = format_number(i, num_level.format)
                        separator = self._numbering_text_separator(body_style, indent_level)
                        prefix_str = f"{indent_spaces}{number_prefix}{separator}"
                        full_text = f"{prefix_str}{clean_text}"
                    elif self._has_number_like_prefix(plain_text):
                        prefix_str = indent_spaces
                        full_text = f"{indent_spaces}{plain_text}"
                    else:
                        sep = node.marker
                        number_prefix = f"{i}{sep}"
                        separator = self._numbering_text_separator(body_style, indent_level)
                        prefix_str = f"{indent_spaces}{number_prefix}{separator}"
                        full_text = f"{prefix_str}{plain_text}"
                    style = self._style_with_hanging_by_level(
                        body_style,
                        indent_level,
                        full_text,
                    )
                    if use_para_indent:
                        style.left_indent = self._list_left_indent_mm(indent_level)
                    _, raw_runs = self._extract_list_item_runs(child, prefix=prefix_str)
                    if numbering_mode == "auto":
                        orig_prefix = plain_text[: len(plain_text) - len(plain_text.lstrip())] + (
                            _NUMBER_LIKE_PREFIX_PATTERN.match(plain_text.lstrip()).group(0)
                            if _NUMBER_LIKE_PREFIX_PATTERN.match(plain_text.lstrip())
                            else ""
                        )
                        body_runs_only = self._strip_inline_sym_from_runs(
                            [r for r in raw_runs if r["text"] != prefix_str], orig_prefix
                        )
                        runs_dicts = [{"text": prefix_str, "bold": False, "italic": False}] + body_runs_only
                    else:
                        runs_dicts = raw_runs
                    if self._runs_are_plain([(r["text"], r["bold"], r["italic"]) for r in runs_dicts]):
                        runs_dicts = []
                    self._add_paragraph(full_text, style, runs=runs_dicts if runs_dicts else None)
                for nested in child.children:
                    if isinstance(nested, (OrderedList, UnorderedList)):
                        self._process_node(nested)
        self._list_depth -= 1

    def _process_unordered_list(self, node: UnorderedList) -> None:
        self._list_depth += 1
        numbering_mode = self._numbering_mode()
        use_para_indent = self._indent_mode() == "paragraph"
        body_style = self._body_style_for_depth(self._list_depth)
        _ul_level_idx = min(self._list_depth, len(self.config.numbering.levels)) - 1
        _ul_num_level = self.config.numbering.levels[_ul_level_idx]
        _MM_TO_PT = 2.835
        body_style.space_before = _ul_num_level.space_before_mm * _MM_TO_PT
        body_style.space_after = _ul_num_level.space_after_mm * _MM_TO_PT
        for child in node.children:
            if isinstance(child, ListItem):
                plain_text = self._extract_list_item_text(child)
                indent_level = self._heading_level + self._list_depth
                if use_para_indent:
                    indent_spaces = ""
                else:
                    indent_spaces = self._indent_spaces(indent_level)
                if plain_text:
                    inline_sym_match = (
                        _INLINE_ADMIN_SYMBOL_RE.match(plain_text)
                        if numbering_mode == "auto"
                        else None
                    )
                    if inline_sym_match:
                        sym = inline_sym_match.group(1)
                        sym_rank = _ADMIN_SYMBOL_RANK.get(sym, 3)
                        effective_depth = self._list_depth + (sym_rank - 2)
                        effective_depth = max(1, effective_depth)
                        indent_level = self._heading_level + effective_depth
                        if use_para_indent:
                            indent_spaces = ""
                        else:
                            indent_spaces = self._indent_spaces(indent_level)
                        effective_body_style = self._body_style_for_depth(effective_depth)
                        effective_body_style.space_before = _ul_num_level.space_before_mm * _MM_TO_PT
                        effective_body_style.space_after = _ul_num_level.space_after_mm * _MM_TO_PT
                        if self._use_business_hierarchy_prefixes():
                            bullet_prefix = self._business_unordered_list_prefix(effective_depth)
                        else:
                            bullet_prefix = sym
                        separator = self._numbering_text_separator(effective_body_style, indent_level)
                        prefix_str = f"{indent_spaces}{bullet_prefix}{separator}"
                        _, body_runs = self._extract_list_item_runs(child)
                        clean_text = _INLINE_ADMIN_SYMBOL_RE.sub("", plain_text, count=1).strip()
                        final_text = f"{prefix_str}{clean_text}"
                        cleaned_runs = self._strip_inline_sym_from_runs(body_runs, inline_sym_match.group(0))
                        runs_dicts = [{"text": prefix_str, "bold": False, "italic": False}] + cleaned_runs
                        style = self._style_with_hanging_by_level(effective_body_style, indent_level, final_text)
                        if use_para_indent:
                            style.left_indent = self._list_left_indent_mm(indent_level)
                    elif self._has_bullet_like_prefix(plain_text):
                        prefix_str = indent_spaces
                        final_text = f"{indent_spaces}{plain_text}"
                        _, runs_dicts = self._extract_list_item_runs(child, prefix=prefix_str)
                        style = self._style_with_hanging_by_level(body_style, indent_level, final_text)
                        if use_para_indent:
                            style.left_indent = self._list_left_indent_mm(indent_level)
                    else:
                        bullet_prefix = self._business_unordered_list_prefix(self._list_depth)
                        separator = self._numbering_text_separator(body_style, indent_level)
                        prefix_str = f"{indent_spaces}{bullet_prefix}{separator}"
                        final_text = f"{prefix_str}{plain_text}"
                        _, runs_dicts = self._extract_list_item_runs(child, prefix=prefix_str)
                        style = self._style_with_hanging_by_level(body_style, indent_level, final_text)
                        if use_para_indent:
                            style.left_indent = self._list_left_indent_mm(indent_level)
                    if self._runs_are_plain([(r["text"], r["bold"], r["italic"]) for r in runs_dicts]):
                        runs_dicts = []
                    self._add_paragraph(final_text, style, runs=runs_dicts if runs_dicts else None)
                for nested in child.children:
                    if isinstance(nested, (OrderedList, UnorderedList)):
                        self._process_node(nested)
        self._list_depth -= 1

    def _process_table(self, node: Table) -> None:
        rows: list[dict] = []
        for child in node.children:
            if isinstance(child, TableRow):
                cells = [self._extract_text(c).strip() for c in child.children if isinstance(c, TableCell)]
                rows.append({"cells": cells, "is_header": bool(child.is_header)})
        if rows:
            self._items.append(
                {
                    "type": "table",
                    "rows": rows,
                    "template": self._get_active_table_template(),
                }
            )

    def _process_image(self, node: Image) -> None:
        src = (node.src or "").strip()
        if not src:
            return

        if self._is_web_url(src):
            downloaded = self._download_remote_image(src)
            if downloaded is None:
                self._add_paragraph(f"[image download failed] {src}", self.config.style.body, align="left")
                return
            image_data, image_ext = downloaded
            self._items.append(
                {
                    "type": "image",
                    "data": image_data,
                    "ext": image_ext,
                    "alt": node.alt or "image",
                    "source": src,
                    "style": self.config.style.body,
                }
            )
            return

        path = Path(src)
        if not path.is_absolute() and self._source_dir is not None:
            path = (self._source_dir / path).resolve()
        self._items.append(
            {
                "type": "image",
                "path": str(path),
                "alt": node.alt or "image",
                "source": src,
                "style": self.config.style.body,
            }
        )

    def _process_hr(self) -> None:
        self._add_paragraph("-" * 48, self.config.style.body, align="center")

    @staticmethod
    def _has_number_like_prefix(text: str) -> bool:
        return _NUMBER_LIKE_PREFIX_PATTERN.match(text or "") is not None

    @staticmethod
    def _has_bullet_like_prefix(text: str) -> bool:
        return _BULLET_LIKE_PREFIX_PATTERN.match(text or "") is not None

    def _numbering_mode(self) -> str:
        mode = getattr(self.config.numbering, "mode", "preserve")
        return mode if mode in {"preserve", "auto", "outline"} else "preserve"

    def _body_style_for_depth(self, list_depth: int) -> CharStyle:
        """리스트 깊이(1-based)에 맞는 본문 CharStyle 복사본 반환.
        depth 1 → body, depth 2 → body2, depth 3 → body3, depth 4+ → body4
        원본 config.style 오염을 막기 위해 복사본을 반환한다.
        """
        mapping = {1: "body", 2: "body2", 3: "body3", 4: "body4"}
        attr = mapping.get(list_depth, "body4")
        src = getattr(self.config.style, attr, self.config.style.body)
        return CharStyle(**src.model_dump())

    def _find_outline_style_id(self, doc, style_name: str) -> Optional[str]:
        """HWP 내장 개요 스타일의 ID를 찾아 반환. 없으면 None."""
        try:
            ns_h = "http://www.hancom.co.kr/hwpml/2011/head"
            header = doc.headers[0] if doc.headers else None
            if header is None:
                return None
            styles_elem = header.element.find(f"{{{ns_h}}}refList/{{{ns_h}}}styles")
            if styles_elem is None:
                return None
            # "개요 N" → engName "Outline N" 으로도 매칭
            eng_equiv = None
            import re as _re
            m = _re.match(r"개요\s*(\d+)", style_name)
            if m:
                eng_equiv = f"Outline {m.group(1)}"
            for style_elem in styles_elem:
                name = style_elem.get("name", "")
                eng_name = style_elem.get("engName", "")
                if name == style_name or (eng_equiv and eng_name == eng_equiv):
                    return style_elem.get("id")
        except Exception:
            return None
        return None

    def _is_body_level(self, heading_level: int) -> bool:
        """heading_level이 본문 위계로 처리되어야 하면 True."""
        body_start = self.config.numbering.body_level_start
        if body_start is None:
            return False
        return heading_level >= body_start

    def _use_business_hierarchy_prefixes(self) -> bool:
        return bool(self.config.numbering.use_business_symbols)

    @staticmethod
    def _business_heading_prefix(level: int) -> str:
        heading_prefixes = {
            1: "",
            2: "□",
            3: "ㅇ",
            4: "-",
            5: "·",
            6: "※",
        }
        return heading_prefixes.get(max(1, int(level)), "※")

    def _business_unordered_list_prefix(self, depth: int) -> str:
        if self._use_business_hierarchy_prefixes():
            bullet_prefixes = {1: "ㅇ", 2: "-", 3: "·", 4: "※"}
            return bullet_prefixes.get(max(1, int(depth)), "※")
        # auto 모드 일반 bullet: NumberingLevel.bullet_symbol 참조
        levels = self.config.numbering.levels
        idx = max(0, int(depth) - 1)
        if levels:
            lv = levels[min(idx, len(levels) - 1)]
            return lv.bullet_symbol or "-"
        return "-"

    @staticmethod
    def _strip_number_like_prefix(text: str) -> str:
        stripped = text.strip()
        if not stripped:
            return stripped
        return _NUMBER_LIKE_PREFIX_PATTERN.sub("", stripped, count=1).strip()

    @staticmethod
    def _strip_hierarchy_like_prefix(text: str) -> str:
        stripped = text.strip()
        if not stripped:
            return stripped

        while True:
            updated = _NUMBER_LIKE_PREFIX_PATTERN.sub("", stripped, count=1).strip()
            if updated != stripped:
                stripped = updated
                continue

            updated = _BULLET_LIKE_PREFIX_PATTERN.sub("", stripped, count=1).strip()
            if updated != stripped:
                stripped = updated
                continue

            return stripped

    @staticmethod
    def _extract_hanging_prefix(text: str) -> str:
        if not text:
            return ""
        if match := _NUMBER_LIKE_PREFIX_PATTERN.match(text):
            return match.group(0)
        if match := _BULLET_LIKE_PREFIX_PATTERN.match(text):
            return match.group(0)

        visible = text.lstrip("\ufeff\u200b")
        leading_spaces = len(visible) - len(visible.lstrip(" "))
        if leading_spaces <= 0:
            return text[: len(text) - len(visible)]
        bom_offset = len(text) - len(visible)
        return text[: bom_offset + leading_spaces]

    def _level_indent(self, level: int):
        """level(1-based)에 해당하는 NumberingLevel 반환. 없으면 전역 IndentConfig로 폴백."""
        levels = self.config.numbering.levels
        if levels and 1 <= level <= len(levels):
            return levels[level - 1]
        # 범위 밖이면 마지막 레벨 재사용
        if levels:
            return levels[-1]
        return self.config.numbering.indent  # IndentConfig 폴백

    @staticmethod
    def _level_indent_defaults() -> dict[str, object]:
        return {
            "per_level_mm": 0.0,
            "per_level_spaces": 2,
            "apply_hanging_indent": False,
            "content_gap_mm": 0.0,
        }

    def _level_indent_value(self, level: int, attr: str):
        lv_cfg = self._level_indent(level)
        value = getattr(lv_cfg, attr)
        if lv_cfg is self.config.numbering.indent:
            return value

        defaults = self._level_indent_defaults()
        if attr not in defaults:
            return value

        global_cfg = self.config.numbering.indent
        global_value = getattr(global_cfg, attr, defaults[attr])
        if value == defaults[attr] and global_value != defaults[attr]:
            return global_value
        return value

    def _indent_spaces(self, level: int) -> str:
        """level 단계의 들여쓰기 공백 문자열. 각 단계 level_spaces 누적."""
        result = ""
        for lv in range(1, max(0, level) + 1):
            unit = max(0, int(self._level_indent_value(lv, "per_level_spaces")))
            result += " " * unit
        return result

    _SPACES_TO_MM = 3.0  # 1칸(per_level_spaces) → mm 환산 기준

    def _indent_mode(self) -> str:
        return getattr(self.config.numbering, "indent_mode", "space")

    def _heading_left_indent_mm(self, level: int) -> float:
        """heading level에 해당하는 left_indent(mm). per_level_spaces 누적 → mm 환산."""
        total_spaces = 0
        for lv in range(1, max(0, level) + 1):
            total_spaces += max(0, int(self._level_indent_value(lv, "per_level_spaces")))
        return total_spaces * self._SPACES_TO_MM

    def _list_left_indent_mm(self, indent_level: int) -> float:
        """indent_level 단계의 left_indent(mm). per_level_spaces 누적 → mm 환산."""
        total_spaces = 0
        for lv in range(1, max(0, indent_level) + 1):
            total_spaces += max(0, int(self._level_indent_value(lv, "per_level_spaces")))
        return total_spaces * self._SPACES_TO_MM

    def _numbering_text_separator(self, style: CharStyle, level: int = 1) -> str:
        """Return visible space(s) between list-number prefix and content text."""
        gap_mm = max(0.0, float(self._level_indent_value(level, "content_gap_mm")))
        one_space_mm = self._estimated_one_space_width_mm(style)
        extra_spaces = int(round(gap_mm / one_space_mm))
        return " " * max(1, 1 + extra_spaces)

    # ── 인라인 서식 runs 추출 ──────────────────────────────────────────────

    def _extract_inline_runs(self, node: AstNode) -> list[tuple[str, bool, bool]]:
        """AST 노드에서 (text, bold, italic) 튜플 리스트를 추출한다."""
        runs: list[tuple[str, bool, bool]] = []
        self._collect_runs(node, False, False, runs)
        return runs

    def _collect_runs(self, node: AstNode, bold: bool, italic: bool, runs: list) -> None:
        """재귀적으로 인라인 서식 run을 수집한다."""
        if isinstance(node, TextRun):
            if node.text:
                runs.append((node.text, bold, italic))
        elif isinstance(node, Bold):
            for child in node.children:
                self._collect_runs(child, True, italic, runs)
        elif isinstance(node, Italic):
            for child in node.children:
                self._collect_runs(child, bold, True, runs)
        elif isinstance(node, (SoftBreak, HardBreak)):
            runs.append((" ", bold, italic))
        elif isinstance(node, Code):
            if node.content:
                runs.append((node.content, bold, italic))
        elif isinstance(node, Link):
            # 링크 텍스트 + URL 표시
            inner_runs: list[tuple[str, bool, bool]] = []
            for child in node.children:
                self._collect_runs(child, bold, italic, inner_runs)
            href = (node.href or "").strip()
            inner_text = "".join(t for t, _, _ in inner_runs)
            if not inner_text or inner_text == href:
                if href:
                    runs.append((href, bold, italic))
            else:
                runs.extend(inner_runs)
                if href:
                    runs.append((f" ({href})", bold, italic))
        else:
            for child in node.children:
                self._collect_runs(child, bold, italic, runs)

    def _runs_are_plain(self, runs: list[tuple[str, bool, bool]]) -> bool:
        """모든 run이 서식 없는 일반 텍스트인지 확인한다."""
        return all(not b and not i for _, b, i in runs)

    def _extract_list_item_runs(
        self, item: ListItem, prefix: str = ""
    ) -> tuple[str, list[dict]]:
        """ListItem에서 (full_text, runs_list) 쌍을 반환한다.

        prefix는 번호/기호 등 서식 없는 접두어. runs_list는
        {'text': ..., 'bold': ..., 'italic': ...} 딕셔너리 리스트.
        """
        body_runs: list[tuple[str, bool, bool]] = []
        for child in item.children:
            if isinstance(child, (OrderedList, UnorderedList)):
                continue
            self._collect_runs(child, False, False, body_runs)
        body_text = "".join(t for t, _, _ in body_runs).strip()
        full_text = f"{prefix}{body_text}" if prefix else body_text

        runs_dicts: list[dict] = []
        if prefix:
            runs_dicts.append({"text": prefix, "bold": False, "italic": False})
        for text, bold, italic in body_runs:
            if text:
                runs_dicts.append({"text": text, "bold": bold, "italic": italic})

        return full_text, runs_dicts

    def _strip_inline_sym_from_runs(
        self, runs_dicts: list[dict], sym_prefix: str
    ) -> list[dict]:
        """runs_dicts 앞부분에서 sym_prefix 문자열을 제거한 새 runs를 반환한다."""
        if not sym_prefix or not runs_dicts:
            return runs_dicts
        result: list[dict] = []
        remaining = sym_prefix
        for run in runs_dicts:
            if remaining:
                t = run["text"]
                if t.startswith(remaining):
                    leftover = t[len(remaining):]
                    remaining = ""
                    if leftover:
                        result.append({"text": leftover, "bold": run["bold"], "italic": run["italic"]})
                elif remaining.startswith(t):
                    remaining = remaining[len(t):]
                    # 이 run 전체가 기호 부분이므로 생략
                else:
                    remaining = ""
                    result.append(run)
            else:
                result.append(run)
        return result

    # ── 기존 텍스트 추출 (하위 호환) ─────────────────────────────────────

    def _extract_text(self, node: AstNode) -> str:
        parts = []
        for child in node.children:
            if isinstance(child, TextRun): parts.append(child.text)
            elif isinstance(child, Link): parts.append(self._extract_link_text(child))
            elif isinstance(child, (Bold, Italic)): parts.append(self._extract_text(child))
            elif isinstance(child, (SoftBreak, HardBreak)): parts.append(" ")
            elif hasattr(child, "content"): parts.append(child.content)
            else: parts.append(self._extract_text(child))
        return "".join(parts)

    def _extract_node_text(self, node: AstNode) -> str:
        if isinstance(node, TextRun):
            return node.text
        if isinstance(node, Link):
            return self._extract_link_text(node)
        if isinstance(node, (SoftBreak, HardBreak)):
            return " "
        if hasattr(node, "content"):
            return str(getattr(node, "content"))
        return self._extract_text(node)

    def _extract_link_text(self, node: Link) -> str:
        display_text = self._extract_text(node).strip()
        href = (node.href or "").strip()
        if not href:
            return display_text
        if not display_text or display_text == href:
            return href
        return f"{display_text} ({href})"

    def _extract_list_item_text(self, item: ListItem) -> str:
        parts: list[str] = []
        for child in item.children:
            if isinstance(child, (OrderedList, UnorderedList)):
                continue
            if isinstance(child, TextRun):
                parts.append(child.text)
            elif isinstance(child, (Bold, Italic, Link)):
                parts.append(self._extract_text(child))
            elif isinstance(child, (SoftBreak, HardBreak)):
                parts.append(" ")
            elif hasattr(child, "content"):
                parts.append(child.content)
            else:
                parts.append(self._extract_text(child))
        return "".join(parts).strip()

    @staticmethod
    def _is_web_url(value: str) -> bool:
        try:
            parsed = urlparse(value)
        except Exception:
            return False
        return parsed.scheme.lower() in {"http", "https"} and bool(parsed.netloc)

    @staticmethod
    def _normalize_image_ext(ext: str) -> str:
        normalized = ext.lower().lstrip(".")
        if normalized in {"jpg", "jpe"}:
            return "jpeg"
        if normalized in {"jpeg", "png", "gif", "bmp", "tiff", "webp"}:
            return normalized
        return "png"

    def _guess_image_ext(self, url: str, content_type: Optional[str]) -> str:
        if content_type:
            mime = content_type.split(";", 1)[0].strip().lower()
            guessed = mimetypes.guess_extension(mime) or ""
            if guessed:
                return self._normalize_image_ext(guessed)

        path = urlparse(url).path
        suffix = Path(path).suffix
        if suffix:
            return self._normalize_image_ext(suffix)
        return "png"

    def _download_remote_image(self, url: str) -> Optional[tuple[bytes, str]]:
        try:
            req = Request(url, headers={"User-Agent": "md2hwp/1.0"})
            with urlopen(req, timeout=15) as resp:
                data = resp.read()
                content_type = resp.headers.get("Content-Type")
            if not data:
                return None
            ext = self._guess_image_ext(url, content_type)
            return data, ext
        except Exception as exc:
            logger.warning("원격 이미지 다운로드 실패: %s (%s)", url, exc)
            return None

    def _add_paragraph(
        self,
        text: str,
        style: CharStyle,
        align: str = "left",
        outline_level: Optional[int] = None,
        runs: Optional[list[dict]] = None,
        outline_style: Optional[str] = None,
    ):
        item: dict = {
            "type": "para",
            "text": text,
            "style": style,
            "align": align,
            "outline_level": outline_level,
        }
        if runs:
            item["runs"] = runs
        if outline_style:
            item["outline_style"] = outline_style
        self._items.append(item)

    def _save_xml_ultimate(self, path: Path):
        ns_p, ns_c, ns_h = "http://www.hancom.co.kr/hwpml/2011/paragraph", "http://www.hancom.co.kr/hwpml/2011/core", "http://www.hancom.co.kr/hwpml/2011/head"
        head = etree.Element(f"{{{ns_h}}}head", nsmap={"hh": ns_h, "hc": ns_c})
        char_prs, para_prs = etree.SubElement(head, f"{{{ns_h}}}charPrs"), etree.SubElement(head, f"{{{ns_h}}}paraPrs")
        style_map = {}
        def get_sid(s: CharStyle, align="left", outline_level: Optional[int] = None):
            key = f"{s.model_dump_json()}_{align}_outline_{outline_level if outline_level is not None else 'none'}"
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
                margin = etree.SubElement(pp, f"{{{ns_h}}}margin")
                margin.set("left", str(int(s.left_indent * 283)))
                margin.set("intent", str(int(s.first_line_indent * 283)))
                heading = etree.SubElement(pp, f"{{{ns_h}}}heading")
                if outline_level is None:
                    heading.set("type", "NONE")
                    heading.set("level", "0")
                else:
                    heading.set("type", "OUTLINE")
                    heading.set("level", str(max(0, min(6, int(outline_level)))))
                heading.set("idRef", "0")
                line_spacing = etree.SubElement(pp, f"{{{ns_h}}}lineSpacing")
                line_spacing.set("type", "PERCENT")
                line_spacing.set("value", str(int(s.line_spacing)))
            return style_map[key]

        sec = etree.Element(f"{{{ns_p}}}sec", nsmap={"hp": ns_p, "hc": ns_c})

        # Inject section properties (page size/orientation/margins) into first paragraph run.
        _dl = self.config.document_layout
        _paper = _dl.paper_size
        _margins = _dl.margins
        _landscape_val = _to_hwpx_orientation(_paper.orientation)
        _sec_p = etree.SubElement(sec, f"{{{ns_p}}}p", paraPrIDRef="0", styleIDRef="0")
        _sec_run = etree.SubElement(_sec_p, f"{{{ns_p}}}run", charPrIDRef="0")
        _sec_pr = etree.SubElement(_sec_run, f"{{{ns_p}}}secPr", textDirection="HORIZONTAL")
        _page_pr = etree.SubElement(
            _sec_pr, f"{{{ns_p}}}pagePr",
            landscape=_landscape_val,
            width=str(self._mm_to_hwp(_paper.width_mm)),
            height=str(self._mm_to_hwp(_paper.height_mm)),
            gutterType="LEFT_ONLY",
        )
        etree.SubElement(
            _page_pr, f"{{{ns_p}}}margin",
            left=str(self._mm_to_hwp(_margins.left)),
            right=str(self._mm_to_hwp(_margins.right)),
            top=str(self._mm_to_hwp(_margins.top)),
            bottom=str(self._mm_to_hwp(_margins.bottom)),
            header=str(self._mm_to_hwp(_margins.header)),
            footer=str(self._mm_to_hwp(_margins.footer)),
            gutter=str(self._mm_to_hwp(_margins.gutter)),
        )
        etree.SubElement(_sec_run, f"{{{ns_p}}}t")

        def get_run_sid(base_style: CharStyle, bold: bool, italic: bool) -> int:
            """base_style에 bold/italic을 덮어씌운 CharStyle의 sid를 반환한다."""
            if bold == base_style.bold and italic == base_style.italic:
                return get_sid(base_style, base_style.align)
            run_style = CharStyle(**base_style.model_dump())
            run_style.bold = bold
            run_style.italic = italic
            return get_sid(run_style, run_style.align)

        images_to_pack: list[dict] = []
        for item in self._items:
            if item["type"] == "para":
                item_style = item["style"]
                sid = get_sid(item_style, item["align"], item.get("outline_level"))
                p = etree.SubElement(sec, f"{{{ns_p}}}p", paraPrIDRef=str(sid))
                item_runs: Optional[list[dict]] = item.get("runs")
                if item_runs:
                    for r in item_runs:
                        run_sid = get_run_sid(item_style, r["bold"], r["italic"])
                        run = etree.SubElement(p, f"{{{ns_p}}}run", charPrIDRef=str(run_sid))
                        etree.SubElement(run, f"{{{ns_p}}}t").text = r["text"]
                else:
                    run = etree.SubElement(p, f"{{{ns_p}}}run", charPrIDRef=str(sid))
                    etree.SubElement(run, f"{{{ns_p}}}t").text = item["text"]
            elif item["type"] == "table":
                rows = item.get("data")
                if rows is None:
                    rows = [r.get("cells", []) for r in item.get("rows", [])]
                if not rows:
                    continue
                col_count = max(len(r) for r in rows)
                if col_count == 0:
                    continue
                tbl = etree.SubElement(sec, f"{{{ns_p}}}table", rowCount=str(len(rows)), colCount=str(col_count))
                for r_data in rows:
                    tr = etree.SubElement(tbl, f"{{{ns_p}}}tr")
                    for c_text in r_data:
                        tc = etree.SubElement(tr, f"{{{ns_p}}}tc")
                        sid = get_sid(self.config.style.table_body, "center")
                        p = etree.SubElement(tc, f"{{{ns_p}}}p", paraPrIDRef=str(sid))
                        run = etree.SubElement(p, f"{{{ns_p}}}run", charPrIDRef=str(sid))
                        etree.SubElement(run, f"{{{ns_p}}}t").text = c_text
            elif item["type"] == "image":
                image_data = item.get("data")
                image_ext = self._normalize_image_ext(str(item.get("ext", "png")))
                if isinstance(image_data, (bytes, bytearray)):
                    img_id = len(images_to_pack) + 1
                    bin_name = f"IMAGE{img_id:04d}.{image_ext}"
                    media_type = mimetypes.guess_type(f"dummy.{image_ext}")[0] or "application/octet-stream"
                    images_to_pack.append(
                        {"bytes": bytes(image_data), "bin_name": bin_name, "media_type": media_type}
                    )
                    p = etree.SubElement(sec, f"{{{ns_p}}}p")
                    run = etree.SubElement(p, f"{{{ns_p}}}run")
                    pic = etree.SubElement(run, f"{{{ns_p}}}pic")
                    etree.SubElement(pic, f"{{{ns_p}}}imgRect", width="14173", height="10000")
                    etree.SubElement(pic, f"{{{ns_p}}}imgData").set("binDataIDRef", bin_name)
                    continue

                img_path_raw = item.get("path")
                if img_path_raw:
                    img_path = Path(img_path_raw)
                    if img_path.exists():
                        img_id = len(images_to_pack) + 1
                        bin_name = f"IMAGE{img_id:04d}{img_path.suffix}"
                        media_type = mimetypes.guess_type(img_path.name)[0] or "application/octet-stream"
                        images_to_pack.append(
                            {"path": img_path, "bin_name": bin_name, "media_type": media_type}
                        )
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

            for idx, img in enumerate(images_to_pack, start=1):
                bin_n = img["bin_name"]
                if "path" in img:
                    src_p = img["path"]
                    zf.write(str(src_p), f"BinData/{bin_n}")
                else:
                    zf.writestr(f"BinData/{bin_n}", img["bytes"])
                media_type = img["media_type"]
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
