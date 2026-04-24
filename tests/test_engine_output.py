"""Regression tests for HWPX output content."""

from __future__ import annotations

from pathlib import Path
import re
import zipfile

from hwpx import HwpxDocument
from lxml import etree

from md2hwp.config.models import BorderStyle, FullConfig, TableCellStyle, TableStyle
from md2hwp.converter.batch import convert_single


FIXTURE_DIR = Path(__file__).parent / "fixtures"


def test_hwpx_output_contains_paragraph_text() -> None:
    input_md = FIXTURE_DIR / "sample_report.md"
    output_hwpx = FIXTURE_DIR / "_engine_non_blank_check.hwpx"

    try:
        convert_single(input_md, output_hwpx, FullConfig())

        with zipfile.ZipFile(output_hwpx) as zf:
            names = set(zf.namelist())
            assert "META-INF/container.xml" in names
            assert "META-INF/manifest.xml" in names
            assert "version.xml" in names
            section_xml = zf.read("Contents/section0.xml")

        root = etree.fromstring(section_xml)
        text_nodes = root.xpath('//*[local-name()="t"]/text()')

        assert any(text.strip() for text in text_nodes)
        xml_text = section_xml.decode("utf-8", errors="replace")
        para_style_ids = set(re.findall(r'paraPrIDRef="(\d+)"', xml_text))
        # In plain-text mode we avoid outline style mapping and keep base paragraph refs.
        assert len(para_style_ids) >= 1
        HwpxDocument.open(str(output_hwpx))
    finally:
        output_hwpx.unlink(missing_ok=True)


def test_list_numbering_and_symbol_sanitization() -> None:
    input_md = FIXTURE_DIR / "_list_sanitize_check.md"
    output_hwpx = FIXTURE_DIR / "_list_sanitize_check.hwpx"

    md_text = "\n".join(
        [
            "1. 2.1. Market Trends",
            "- first bullet",
            "---",
        ]
    )

    try:
        input_md.write_text(md_text, encoding="utf-8")
        config = FullConfig()
        config.numbering.mode = "auto"
        convert_single(input_md, output_hwpx, config)

        with zipfile.ZipFile(output_hwpx) as zf:
            section_xml = zf.read("Contents/section0.xml")
        xml_text = section_xml.decode("utf-8", errors="replace")

        text_nodes = re.findall(r"<hp:t>(.*?)</hp:t>", xml_text)
        merged_text = "\n".join(text_nodes)

        # Should not duplicate numbering when the text already starts with numbering.
        assert "2.1. Market Trends" in merged_text
        assert re.search(r"\d+[.)]\s+2\.1\.\s+Market Trends", merged_text) is None

        # Unknown symbol from broken source should never appear.
        assert "\uCA8C" not in merged_text
        # Horizontal rule should be ASCII-safe.
        assert "-" * 48 in merged_text
    finally:
        input_md.unlink(missing_ok=True)
        output_hwpx.unlink(missing_ok=True)


def test_number_prefix_detection_variants() -> None:
    from md2hwp.converter.engine import HwpxBuilder

    assert HwpxBuilder._has_number_like_prefix("1. 개요")
    assert HwpxBuilder._has_number_like_prefix("1.개요")
    assert HwpxBuilder._has_number_like_prefix("2.1. 대외 환경")
    assert HwpxBuilder._has_number_like_prefix("2.1.대외 환경")
    assert HwpxBuilder._has_number_like_prefix("(1) 개요")
    assert HwpxBuilder._has_number_like_prefix("I. 개요")
    assert HwpxBuilder._has_number_like_prefix("A) 개요")
    assert HwpxBuilder._has_number_like_prefix("가. 개요")
    assert HwpxBuilder._has_number_like_prefix("\ufeff1. 개요")
    assert HwpxBuilder._has_number_like_prefix("## 1. 개요")
    assert HwpxBuilder._has_number_like_prefix("> 2.1. 대외 환경")

    assert not HwpxBuilder._has_number_like_prefix("개요 1")
    assert not HwpxBuilder._has_number_like_prefix("항목")


def test_hierarchy_indentation_for_heading_and_body() -> None:
    input_md = FIXTURE_DIR / "_hierarchy_indent_check.md"
    output_hwpx = FIXTURE_DIR / "_hierarchy_indent_check.hwpx"

    md_text = "\n".join(
        [
            "# H1",
            "body-1",
            "## H2",
            "body-2",
            "1. item-1",
            "   1. item-1-1",
        ]
    )

    try:
        input_md.write_text(md_text, encoding="utf-8")
        config = FullConfig()
        config.numbering.mode = "auto"
        convert_single(input_md, output_hwpx, config)

        with zipfile.ZipFile(output_hwpx) as zf:
            section_xml = zf.read("Contents/section0.xml").decode("utf-8", errors="replace")

        text_nodes = re.findall(r"<hp:t>(.*?)</hp:t>", section_xml)

        # Auto mode: numbers are rendered as plain text, not HWP outline fields.
        assert "1. H1" in text_nodes
        assert "  body-1" in text_nodes
        assert "  가. H2" in text_nodes
        assert "    body-2" in text_nodes
        assert "      1. item-1" in text_nodes
        assert any(
            node.startswith("        ") and node.strip().endswith("item-1-1")
            for node in text_nodes
        )
    finally:
        input_md.unlink(missing_ok=True)
        output_hwpx.unlink(missing_ok=True)


def test_style_config_font_and_typography_are_applied() -> None:
    input_md = FIXTURE_DIR / "_style_apply_check.md"
    output_hwpx = FIXTURE_DIR / "_style_apply_check.hwpx"

    md_text = "\n".join(
        [
            "# Styled Title",
            "Body text line.",
        ]
    )

    config = FullConfig()
    config.style.heading1.font_name = "MyCustomFont"
    config.style.heading1.font_size = 21
    config.style.heading1.char_width = 88
    config.style.heading1.letter_spacing = 4
    config.style.heading1.line_spacing = 180
    config.style.body.font_name = "MyCustomFont"
    config.style.body.font_size = 13
    config.style.body.char_width = 92
    config.style.body.letter_spacing = 2
    config.style.body.line_spacing = 210

    ns = {
        "hp": "http://www.hancom.co.kr/hwpml/2011/paragraph",
        "hh": "http://www.hancom.co.kr/hwpml/2011/head",
    }

    try:
        input_md.write_text(md_text, encoding="utf-8")
        convert_single(input_md, output_hwpx, config)

        with zipfile.ZipFile(output_hwpx) as zf:
            section_root = etree.fromstring(zf.read("Contents/section0.xml"))
            header_root = etree.fromstring(zf.read("Contents/header.xml"))

        title_para = section_root.xpath('.//hp:p[.//hp:t[contains(text(), "Styled Title")]]', namespaces=ns)[0]
        body_para = section_root.xpath('.//hp:p[.//hp:t[contains(text(), "Body text line.")]]', namespaces=ns)[0]

        title_char_id = title_para.xpath("./hp:run[1]/@charPrIDRef", namespaces=ns)[0]
        body_char_id = body_para.xpath("./hp:run[1]/@charPrIDRef", namespaces=ns)[0]
        body_para_id = body_para.xpath("./@paraPrIDRef", namespaces=ns)[0]

        assert title_char_id != "0"
        assert body_char_id != "0"
        assert body_para_id != "0"

        title_char = header_root.xpath(f'.//hh:charProperties/hh:charPr[@id="{title_char_id}"]', namespaces=ns)[0]
        body_char = header_root.xpath(f'.//hh:charProperties/hh:charPr[@id="{body_char_id}"]', namespaces=ns)[0]
        body_para_pr = header_root.xpath(f'.//hh:paraProperties/hh:paraPr[@id="{body_para_id}"]', namespaces=ns)[0]

        assert title_char.get("height") == "2100"
        assert body_char.get("height") == "1300"
        assert body_char.xpath("./hh:ratio/@hangul", namespaces=ns)[0] == "92"
        assert body_char.xpath("./hh:spacing/@hangul", namespaces=ns)[0] == "2"
        assert "210" in body_para_pr.xpath(".//hh:lineSpacing/@value", namespaces=ns)

        body_font_id = body_char.xpath("./hh:fontRef/@hangul", namespaces=ns)[0]
        assert header_root.xpath(
            f'.//hh:fontfaces/hh:fontface[@lang="HANGUL"]/hh:font[@id="{body_font_id}" and @face="MyCustomFont"]',
            namespaces=ns,
        )
    finally:
        input_md.unlink(missing_ok=True)
        output_hwpx.unlink(missing_ok=True)


def test_table_template_applies_width_and_cell_appearance() -> None:
    input_md = FIXTURE_DIR / "_table_template_apply_check.md"
    output_hwpx = FIXTURE_DIR / "_table_template_apply_check.hwpx"

    md_text = "\n".join(
        [
            "| H1 | H2 | H3 |",
            "|---|---|---|",
            "| A | B | C |",
            "| D | E | F |",
        ]
    )

    config = FullConfig()
    config.table_templates.templates["custom_table"] = TableStyle(
        name="custom_table",
        display_name="Custom Table",
        fit_to_column=True,
        width_percent=100,
        header_style=TableCellStyle(
            background_color="#112233",
            font_color="#FFFFFF",
            bold=True,
            align="center",
            border_bottom=BorderStyle(type="solid", width=1.8, color="#334455"),
        ),
        body_style=TableCellStyle(
            background_color="#FFFFFF",
            font_color="#000000",
            bold=False,
            align="left",
        ),
        border_style=BorderStyle(type="solid", width=0.5, color="#000000"),
        alternate_row_color="#F2F4F8",
    )
    config.table_templates.default_template = "custom_table"

    ns = {
        "hp": "http://www.hancom.co.kr/hwpml/2011/paragraph",
        "hh": "http://www.hancom.co.kr/hwpml/2011/head",
        "hc": "http://www.hancom.co.kr/hwpml/2011/core",
    }

    try:
        input_md.write_text(md_text, encoding="utf-8")
        convert_single(input_md, output_hwpx, config)

        with zipfile.ZipFile(output_hwpx) as zf:
            section_root = etree.fromstring(zf.read("Contents/section0.xml"))
            header_root = etree.fromstring(zf.read("Contents/header.xml"))

        table_node = section_root.xpath(".//hp:tbl", namespaces=ns)[0]
        table_width = int(table_node.xpath("./hp:sz/@width", namespaces=ns)[0])
        expected_width = int(
            (config.document_layout.paper_size.width_mm
             - config.document_layout.margins.left
             - config.document_layout.margins.right
             - config.document_layout.margins.gutter) * 283.465
        )
        assert abs(table_width - expected_width) <= 5

        rows = table_node.xpath("./hp:tr", namespaces=ns)
        header_ref = rows[0].xpath("./hp:tc[1]/@borderFillIDRef", namespaces=ns)[0]
        body_first_ref = rows[1].xpath("./hp:tc[1]/@borderFillIDRef", namespaces=ns)[0]
        body_second_ref = rows[2].xpath("./hp:tc[1]/@borderFillIDRef", namespaces=ns)[0]

        assert header_ref != body_first_ref
        assert body_first_ref != body_second_ref

        header_fill = header_root.xpath(f'.//hh:borderFills/hh:borderFill[@id="{header_ref}"]', namespaces=ns)[0]
        header_bg = header_fill.xpath("./hc:fillBrush/hc:winBrush/@faceColor", namespaces=ns)[0]
        assert header_bg.upper() == "#112233"
    finally:
        input_md.unlink(missing_ok=True)
        output_hwpx.unlink(missing_ok=True)


def test_table_template_enhanced_geometry_and_border_controls() -> None:
    input_md = FIXTURE_DIR / "_table_template_enhanced_check.md"
    output_hwpx = FIXTURE_DIR / "_table_template_enhanced_check.hwpx"

    md_text = "\n".join(
        [
            "| H1 | H2 |",
            "|---|---|",
            "| A | B |",
            "| C | D |",
        ]
    )

    config = FullConfig()
    config.table_templates.templates["enhanced_table"] = TableStyle(
        name="enhanced_table",
        display_name="Enhanced Table",
        fit_to_column=False,
        fixed_width_mm=120.0,
        table_align="center",
        cell_padding_mm=1.5,
        header_row_height_mm=10.0,
        body_row_height_mm=8.0,
        header_style=TableCellStyle(
            background_color="#223344",
            font_color="#FFFFFF",
            bold=True,
            align="center",
            vertical_align="top",
        ),
        body_style=TableCellStyle(
            background_color="#FFFFFF",
            font_color="#111111",
            bold=False,
            align="left",
            vertical_align="bottom",
        ),
        border_style=BorderStyle(type="solid", width=0.4, color="#000000"),
        outer_border_style=BorderStyle(type="solid", width=1.1, color="#AA0000"),
        inner_border_style=BorderStyle(type="solid", width=0.3, color="#0044AA"),
    )
    config.table_templates.default_template = "enhanced_table"

    ns = {
        "hp": "http://www.hancom.co.kr/hwpml/2011/paragraph",
        "hh": "http://www.hancom.co.kr/hwpml/2011/head",
    }

    def mm_to_hwp(mm: float) -> int:
        return int(round(mm * 283.465))

    try:
        input_md.write_text(md_text, encoding="utf-8")
        convert_single(input_md, output_hwpx, config)

        with zipfile.ZipFile(output_hwpx) as zf:
            section_root = etree.fromstring(zf.read("Contents/section0.xml"))
            header_root = etree.fromstring(zf.read("Contents/header.xml"))

        table_node = section_root.xpath(".//hp:tbl", namespaces=ns)[0]
        table_width = int(table_node.xpath("./hp:sz/@width", namespaces=ns)[0])
        assert abs(table_width - mm_to_hwp(120.0)) <= 5
        assert table_node.xpath("./hp:pos/@horzAlign", namespaces=ns)[0] == "CENTER"

        rows = table_node.xpath("./hp:tr", namespaces=ns)
        header_cell = rows[0].xpath("./hp:tc[1]", namespaces=ns)[0]
        body_cell = rows[1].xpath("./hp:tc[1]", namespaces=ns)[0]
        assert header_cell.get("hasMargin") == "1"
        assert int(header_cell.xpath("./hp:cellMargin/@left", namespaces=ns)[0]) == mm_to_hwp(1.5)
        assert int(header_cell.xpath("./hp:cellSz/@height", namespaces=ns)[0]) == mm_to_hwp(10.0)
        assert int(body_cell.xpath("./hp:cellSz/@height", namespaces=ns)[0]) == mm_to_hwp(8.0)
        assert header_cell.xpath("./hp:subList/@vertAlign", namespaces=ns)[0] == "TOP"
        assert body_cell.xpath("./hp:subList/@vertAlign", namespaces=ns)[0] == "BOTTOM"

        table_ref = table_node.xpath("./@borderFillIDRef", namespaces=ns)[0]
        cell_ref = header_cell.xpath("./@borderFillIDRef", namespaces=ns)[0]
        table_fill = header_root.xpath(f'.//hh:borderFills/hh:borderFill[@id="{table_ref}"]', namespaces=ns)[0]
        cell_fill = header_root.xpath(f'.//hh:borderFills/hh:borderFill[@id="{cell_ref}"]', namespaces=ns)[0]

        assert table_fill.xpath("./hh:leftBorder/@color", namespaces=ns)[0].upper() == "#AA0000"
        assert cell_fill.xpath("./hh:leftBorder/@color", namespaces=ns)[0].upper() == "#0044AA"
    finally:
        input_md.unlink(missing_ok=True)
        output_hwpx.unlink(missing_ok=True)


def test_document_layout_margins_and_header_footer_are_applied() -> None:
    input_md = FIXTURE_DIR / "_document_layout_check.md"
    output_hwpx = FIXTURE_DIR / "_document_layout_check.hwpx"

    md_text = "문단 내용"
    config = FullConfig()
    config.document_layout.margins.top = 28.0
    config.document_layout.margins.bottom = 17.0
    config.document_layout.margins.left = 21.0
    config.document_layout.margins.right = 14.0
    config.document_layout.margins.header = 9.0
    config.document_layout.margins.footer = 8.0
    config.document_layout.header.enabled = True
    config.document_layout.header.text = "머릿말 테스트"
    config.document_layout.footer.enabled = True
    config.document_layout.footer.text = "꼬릿말 테스트"

    ns = {
        "hp": "http://www.hancom.co.kr/hwpml/2011/paragraph",
    }

    def mm_to_hwp(mm: float) -> int:
        return int(round(mm * 283.465))

    try:
        input_md.write_text(md_text, encoding="utf-8")
        convert_single(input_md, output_hwpx, config)

        with zipfile.ZipFile(output_hwpx) as zf:
            section_root = etree.fromstring(zf.read("Contents/section0.xml"))

        margin = section_root.xpath(".//hp:secPr/hp:pagePr/hp:margin", namespaces=ns)[0]
        assert int(margin.get("top", "0")) == mm_to_hwp(28.0)
        assert int(margin.get("bottom", "0")) == mm_to_hwp(17.0)
        assert int(margin.get("left", "0")) == mm_to_hwp(21.0)
        assert int(margin.get("right", "0")) == mm_to_hwp(14.0)
        assert int(margin.get("header", "0")) == mm_to_hwp(9.0)
        assert int(margin.get("footer", "0")) == mm_to_hwp(8.0)

        section_text = etree.tostring(section_root, encoding="unicode")
        assert "머릿말 테스트" in section_text
        assert "꼬릿말 테스트" in section_text
    finally:
        input_md.unlink(missing_ok=True)
        output_hwpx.unlink(missing_ok=True)


def test_document_orientation_uses_hancom_pagepr_enum_mapping() -> None:
    portrait_input = FIXTURE_DIR / "_orientation_portrait_check.md"
    portrait_output = FIXTURE_DIR / "_orientation_portrait_check.hwpx"
    landscape_output = FIXTURE_DIR / "_orientation_landscape_check.hwpx"

    ns = {
        "hp": "http://www.hancom.co.kr/hwpml/2011/paragraph",
    }

    try:
        portrait_input.write_text("orientation", encoding="utf-8")

        portrait_config = FullConfig()
        landscape_config = FullConfig()
        landscape_config.document_layout.paper_size.orientation = "landscape"

        convert_single(portrait_input, portrait_output, portrait_config)
        convert_single(portrait_input, landscape_output, landscape_config)

        with zipfile.ZipFile(portrait_output) as zf:
            portrait_root = etree.fromstring(zf.read("Contents/section0.xml"))
        with zipfile.ZipFile(landscape_output) as zf:
            landscape_root = etree.fromstring(zf.read("Contents/section0.xml"))

        portrait_page_pr = portrait_root.xpath(".//hp:secPr/hp:pagePr", namespaces=ns)[0]
        landscape_page_pr = landscape_root.xpath(".//hp:secPr/hp:pagePr", namespaces=ns)[0]

        # Hancom interprets these enum labels opposite to their English names.
        assert portrait_page_pr.get("landscape") == "WIDELY"
        assert landscape_page_pr.get("landscape") == "PORTRAIT"
    finally:
        portrait_input.unlink(missing_ok=True)
        portrait_output.unlink(missing_ok=True)
        landscape_output.unlink(missing_ok=True)


def test_markdown_link_preserves_url_text() -> None:
    input_md = FIXTURE_DIR / "_link_preserve_check.md"
    output_hwpx = FIXTURE_DIR / "_link_preserve_check.hwpx"

    md_text = "참고: [OpenAI](https://openai.com)"

    try:
        input_md.write_text(md_text, encoding="utf-8")
        config = FullConfig()
        config.numbering.mode = "auto"
        convert_single(input_md, output_hwpx, config)

        with zipfile.ZipFile(output_hwpx) as zf:
            section_xml = zf.read("Contents/section0.xml").decode("utf-8", errors="replace")

        text_nodes = re.findall(r"<hp:t[^>]*>(.*?)</hp:t>", section_xml)
        merged_text = "\n".join(text_nodes)
        assert "OpenAI (https://openai.com)" in merged_text
    finally:
        input_md.unlink(missing_ok=True)
        output_hwpx.unlink(missing_ok=True)


def test_heading_paragraphs_are_plain_text_in_auto_mode() -> None:
    """Auto mode renders numbers as plain text (NONE type) to avoid HWP field-numbering side effects.

    HWP outline-type paragraphs cause: number stuck flush-left, no leading indent,
    custom gap between number and text, and the number deletes as a single field unit.
    Plain-text rendering avoids all of these.
    """
    input_md = FIXTURE_DIR / "_heading_outline_check.md"
    output_hwpx = FIXTURE_DIR / "_heading_outline_check.hwpx"

    md_text = "\n".join(
        [
            "# 제목1",
            "본문",
            "## 제목2",
            "### 제목3",
        ]
    )

    ns = {
        "hp": "http://www.hancom.co.kr/hwpml/2011/paragraph",
        "hh": "http://www.hancom.co.kr/hwpml/2011/head",
    }

    try:
        input_md.write_text(md_text, encoding="utf-8")
        config = FullConfig()
        config.numbering.mode = "auto"
        convert_single(input_md, output_hwpx, config)

        with zipfile.ZipFile(output_hwpx) as zf:
            section_root = etree.fromstring(zf.read("Contents/section0.xml"))
            header_root = etree.fromstring(zf.read("Contents/header.xml"))
            section_xml = zf.read("Contents/section0.xml").decode("utf-8", errors="replace")

        def para_heading_type(text: str) -> str:
            para = section_root.xpath(f'.//hp:p[.//hp:t[contains(text(), "{text}")]]', namespaces=ns)[0]
            para_id = para.xpath("./@paraPrIDRef", namespaces=ns)[0]
            para_pr = header_root.xpath(f'.//hh:paraProperties/hh:paraPr[@id="{para_id}"]', namespaces=ns)[0]
            heading = para_pr.xpath("./hh:heading", namespaces=ns)[0]
            return heading.get("type", "")

        # Numbers are embedded as plain text; heading type must be NONE (not OUTLINE field).
        text_nodes = re.findall(r"<hp:t>(.*?)</hp:t>", section_xml)
        assert any("제목1" in t for t in text_nodes), "H1 text not found"
        assert any("제목2" in t for t in text_nodes), "H2 text not found"
        assert any("제목3" in t for t in text_nodes), "H3 text not found"

        assert para_heading_type("제목1") == "NONE"
        assert para_heading_type("제목2") == "NONE"
        assert para_heading_type("제목3") == "NONE"
    finally:
        input_md.unlink(missing_ok=True)
        output_hwpx.unlink(missing_ok=True)


def test_remote_image_is_downloaded_and_embedded(monkeypatch) -> None:
    md_text = "![샘플](https://example.com/sample.png)"

    png_bytes = (
        b"\x89PNG\r\n\x1a\n"
        b"\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
        b"\x00\x00\x00\x0cIDATx\x9cc\xf8\xff\xff?\x00\x05\xfe\x02\xfeA\xa6`\x9b"
        b"\x00\x00\x00\x00IEND\xaeB`\x82"
    )

    from md2hwp.converter.engine import HwpxBuilder

    def fake_download(self, url: str):
        return png_bytes, "png"

    monkeypatch.setattr(HwpxBuilder, "_download_remote_image", fake_download)
    input_md = FIXTURE_DIR / "_remote_image_check.md"
    output_hwpx = FIXTURE_DIR / "_remote_image_check.hwpx"

    try:
        input_md.write_text(md_text, encoding="utf-8")
        convert_single(input_md, output_hwpx, FullConfig())

        with zipfile.ZipFile(output_hwpx) as zf:
            names = zf.namelist()
        assert any(name.startswith("BinData/") for name in names)
    finally:
        input_md.unlink(missing_ok=True)
        output_hwpx.unlink(missing_ok=True)


def test_hierarchy_spacing_only_disables_hanging_indent() -> None:
    input_md = FIXTURE_DIR / "_hanging_indent_check.md"
    output_hwpx = FIXTURE_DIR / "_hanging_indent_check.hwpx"

    md_text = "\n".join(
        [
            "## H2",
            "body paragraph line",
            "1. list item one",
        ]
    )

    ns = {
        "hp": "http://www.hancom.co.kr/hwpml/2011/paragraph",
        "hh": "http://www.hancom.co.kr/hwpml/2011/head",
        "hc": "http://www.hancom.co.kr/hwpml/2011/core",
    }

    try:
        input_md.write_text(md_text, encoding="utf-8")
        convert_single(input_md, output_hwpx, FullConfig())

        with zipfile.ZipFile(output_hwpx) as zf:
            section_root = etree.fromstring(zf.read("Contents/section0.xml"))
            header_root = etree.fromstring(zf.read("Contents/header.xml"))

        body_para = section_root.xpath('.//hp:p[.//hp:t[contains(text(), "body paragraph line")]]', namespaces=ns)[0]
        list_para = section_root.xpath('.//hp:p[.//hp:t[contains(text(), "list item one")]]', namespaces=ns)[0]

        body_para_id = body_para.xpath("./@paraPrIDRef", namespaces=ns)[0]
        list_para_id = list_para.xpath("./@paraPrIDRef", namespaces=ns)[0]
        body_text = body_para.xpath(".//hp:t/text()", namespaces=ns)[0]
        list_text = list_para.xpath(".//hp:t/text()", namespaces=ns)[0]

        body_intent = int(
            header_root.xpath(
                f'.//hh:paraProperties/hh:paraPr[@id="{body_para_id}"]//hh:margin/hc:intent/@value',
                namespaces=ns,
            )[0]
        )
        list_intent = int(
            header_root.xpath(
                f'.//hh:paraProperties/hh:paraPr[@id="{list_para_id}"]//hh:margin/hc:intent/@value',
                namespaces=ns,
            )[0]
        )

        assert body_intent == 0
        assert list_intent == 0
        assert body_text.startswith("    ")
        assert list_text.startswith("    ")
    finally:
        input_md.unlink(missing_ok=True)
        output_hwpx.unlink(missing_ok=True)


def test_zero_hanging_step_and_zero_gap_do_not_create_extra_spacing() -> None:
    input_md = FIXTURE_DIR / "_number_gap_zero_check.md"
    output_hwpx = FIXTURE_DIR / "_number_gap_zero_check.hwpx"

    md_text = "1. first item"
    config = FullConfig()
    config.numbering.mode = "preserve"
    config.numbering.indent.per_level_spaces = 0
    config.numbering.indent.apply_hanging_indent = True
    config.numbering.indent.per_level_mm = 0.0
    config.numbering.indent.content_gap_mm = 0.0
    ns = {
        "hp": "http://www.hancom.co.kr/hwpml/2011/paragraph",
        "hh": "http://www.hancom.co.kr/hwpml/2011/head",
        "hc": "http://www.hancom.co.kr/hwpml/2011/core",
    }

    try:
        input_md.write_text(md_text, encoding="utf-8")
        convert_single(input_md, output_hwpx, config)
        with zipfile.ZipFile(output_hwpx) as zf:
            section_xml = zf.read("Contents/section0.xml").decode("utf-8", errors="replace")
            section_root = etree.fromstring(zf.read("Contents/section0.xml"))
            header_root = etree.fromstring(zf.read("Contents/header.xml"))

        text_nodes = re.findall(r"<hp:t[^>]*>(.*?)</hp:t>", section_xml)
        merged = "\n".join(text_nodes)
        assert "1. first item" in merged
        assert "1.  first item" not in merged

        list_para = section_root.xpath('.//hp:p[.//hp:t[contains(text(), "first item")]]', namespaces=ns)[0]
        list_para_id = list_para.xpath("./@paraPrIDRef", namespaces=ns)[0]
        list_intent = int(
            header_root.xpath(
                f'.//hh:paraProperties/hh:paraPr[@id="{list_para_id}"]//hh:margin/hc:intent/@value',
                namespaces=ns,
            )[0]
        )
        list_left = int(
            header_root.xpath(
                f'.//hh:paraProperties/hh:paraPr[@id="{list_para_id}"]//hh:margin/hc:left/@value',
                namespaces=ns,
            )[0]
        )

        assert list_intent < 0
        assert list_left > 0
    finally:
        input_md.unlink(missing_ok=True)
        output_hwpx.unlink(missing_ok=True)


def test_zero_step_hanging_applies_to_plain_bullet_prefix_paragraphs() -> None:
    input_md = FIXTURE_DIR / "_plain_bullet_hanging_check.md"
    output_hwpx = FIXTURE_DIR / "_plain_bullet_hanging_check.hwpx"

    md_text = "ㅇ 포항을 중심으로 한 경북 이차전지 산업 클러스터"
    config = FullConfig()
    config.numbering.indent.per_level_spaces = 0
    config.numbering.indent.apply_hanging_indent = True
    config.numbering.indent.per_level_mm = 0.0

    ns = {
        "hp": "http://www.hancom.co.kr/hwpml/2011/paragraph",
        "hh": "http://www.hancom.co.kr/hwpml/2011/head",
        "hc": "http://www.hancom.co.kr/hwpml/2011/core",
    }

    try:
        input_md.write_text(md_text, encoding="utf-8")
        convert_single(input_md, output_hwpx, config)

        with zipfile.ZipFile(output_hwpx) as zf:
            section_root = etree.fromstring(zf.read("Contents/section0.xml"))
            header_root = etree.fromstring(zf.read("Contents/header.xml"))

        para = section_root.xpath('.//hp:p[.//hp:t[contains(text(), "포항을 중심으로")]]', namespaces=ns)[0]
        para_id = para.xpath("./@paraPrIDRef", namespaces=ns)[0]
        intent = int(
            header_root.xpath(
                f'.//hh:paraProperties/hh:paraPr[@id="{para_id}"]//hh:margin/hc:intent/@value',
                namespaces=ns,
            )[0]
        )
        left = int(
            header_root.xpath(
                f'.//hh:paraProperties/hh:paraPr[@id="{para_id}"]//hh:margin/hc:left/@value',
                namespaces=ns,
            )[0]
        )

        assert intent < 0
        assert left > 0
    finally:
        input_md.unlink(missing_ok=True)
        output_hwpx.unlink(missing_ok=True)


def test_hierarchy_auto_hanging_indent_can_be_enabled() -> None:
    input_md = FIXTURE_DIR / "_auto_hanging_indent_check.md"
    output_hwpx = FIXTURE_DIR / "_auto_hanging_indent_check.hwpx"

    md_text = "\n".join(
        [
            "## H2",
            "body paragraph line",
            "1. list item one",
        ]
    )

    ns = {
        "hp": "http://www.hancom.co.kr/hwpml/2011/paragraph",
        "hh": "http://www.hancom.co.kr/hwpml/2011/head",
        "hc": "http://www.hancom.co.kr/hwpml/2011/core",
    }

    config = FullConfig()
    config.numbering.indent.apply_hanging_indent = True
    config.numbering.indent.per_level_mm = 3.0

    try:
        input_md.write_text(md_text, encoding="utf-8")
        convert_single(input_md, output_hwpx, config)

        with zipfile.ZipFile(output_hwpx) as zf:
            section_root = etree.fromstring(zf.read("Contents/section0.xml"))
            header_root = etree.fromstring(zf.read("Contents/header.xml"))

        body_para = section_root.xpath('.//hp:p[.//hp:t[contains(text(), "body paragraph line")]]', namespaces=ns)[0]
        list_para = section_root.xpath('.//hp:p[.//hp:t[contains(text(), "list item one")]]', namespaces=ns)[0]

        body_para_id = body_para.xpath("./@paraPrIDRef", namespaces=ns)[0]
        list_para_id = list_para.xpath("./@paraPrIDRef", namespaces=ns)[0]

        body_intent = int(
            header_root.xpath(
                f'.//hh:paraProperties/hh:paraPr[@id="{body_para_id}"]//hh:margin/hc:intent/@value',
                namespaces=ns,
            )[0]
        )
        body_left = int(
            header_root.xpath(
                f'.//hh:paraProperties/hh:paraPr[@id="{body_para_id}"]//hh:margin/hc:left/@value',
                namespaces=ns,
            )[0]
        )
        list_intent = int(
            header_root.xpath(
                f'.//hh:paraProperties/hh:paraPr[@id="{list_para_id}"]//hh:margin/hc:intent/@value',
                namespaces=ns,
            )[0]
        )
        list_left = int(
            header_root.xpath(
                f'.//hh:paraProperties/hh:paraPr[@id="{list_para_id}"]//hh:margin/hc:left/@value',
                namespaces=ns,
            )[0]
        )

        assert body_intent < 0
        assert list_intent < 0
        assert abs(list_intent) > abs(body_intent)
        # Prefix-based hanging indent should keep the first line outdented exactly
        # by the same amount as the continuation-line left indent.
        assert abs(body_intent) >= body_left
        assert abs(list_intent) >= list_left
    finally:
        input_md.unlink(missing_ok=True)
        output_hwpx.unlink(missing_ok=True)


def test_full_sample_lists_are_deeper_than_section_body() -> None:
    input_md = FIXTURE_DIR / "full_sample_report.md"
    output_hwpx = FIXTURE_DIR / "_full_sample_indent_check.hwpx"

    ns = {
        "hp": "http://www.hancom.co.kr/hwpml/2011/paragraph",
        "hh": "http://www.hancom.co.kr/hwpml/2011/head",
        "hc": "http://www.hancom.co.kr/hwpml/2011/core",
    }

    try:
        convert_single(input_md, output_hwpx, FullConfig())

        with zipfile.ZipFile(output_hwpx) as zf:
            section_root = etree.fromstring(zf.read("Contents/section0.xml"))

        # 단락 내 모든 <hp:t> 텍스트를 합쳐서 검색 (runs 분리 대응)
        all_paras = section_root.xpath(".//hp:p", namespaces=ns)

        def para_full_text(p) -> str:
            return "".join(t.text or "" for t in p.xpath(".//hp:t", namespaces=ns))

        body_para = next(
            p for p in all_paras if "사내 설문 조사 결과" in para_full_text(p)
        )
        list_para = next(
            p for p in all_paras if "데이터 파편화" in para_full_text(p)
        )

        # 들여쓰기: 단락 내 모든 <hp:t> 텍스트를 합쳐 leading spaces로 확인
        body_full = para_full_text(body_para)
        list_full = para_full_text(list_para)
        body_indent = len(body_full) - len(body_full.lstrip(" "))
        list_indent = len(list_full) - len(list_full.lstrip(" "))

        assert list_indent > body_indent
    finally:
        output_hwpx.unlink(missing_ok=True)
