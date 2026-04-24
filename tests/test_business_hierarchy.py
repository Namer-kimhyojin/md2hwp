from __future__ import annotations

from pathlib import Path
import re
import zipfile

from md2hwp.config.models import FullConfig
from md2hwp.converter.batch import convert_single


FIXTURE_DIR = Path(__file__).parent / "fixtures"


def test_auto_hanging_uses_business_hierarchy_symbols_for_headings_and_bullets() -> None:
    input_md = FIXTURE_DIR / "_business_hierarchy_style_check.md"
    output_hwpx = FIXTURE_DIR / "_business_hierarchy_style_check.hwpx"

    md_text = "\n".join(
        [
            "# 사업 추진 배경",
            "## 포항 이차전지 산업 현황 및 인력 수요",
            "- 포항을 중심으로 한 경북 이차전지 산업 클러스터",
            "  - 에코프로(양극재 제조)",
        ]
    )

    try:
        input_md.write_text(md_text, encoding="utf-8")
        config = FullConfig()
        config.numbering.mode = "auto"
        config.numbering.indent.apply_hanging_indent = True
        convert_single(input_md, output_hwpx, config)

        with zipfile.ZipFile(output_hwpx) as zf:
            section_xml = zf.read("Contents/section0.xml").decode("utf-8", errors="replace")

        text_nodes = re.findall(r"<hp:t>(.*?)</hp:t>", section_xml)

        assert "사업 추진 배경" in text_nodes
        assert "  □ 포항 이차전지 산업 현황 및 인력 수요" in text_nodes
        assert "      ㅇ 포항을 중심으로 한 경북 이차전지 산업 클러스터" in text_nodes
        assert "        - 에코프로(양극재 제조)" in text_nodes
    finally:
        input_md.unlink(missing_ok=True)
        output_hwpx.unlink(missing_ok=True)
