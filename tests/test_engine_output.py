"""Regression tests for HWPX output content."""

from __future__ import annotations

from pathlib import Path
import re
import zipfile

from hwpx import HwpxDocument
from lxml import etree

from md2hwp.config.models import FullConfig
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
        convert_single(input_md, output_hwpx, FullConfig())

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
