"""md2hwp 통합 테스트."""

from pathlib import Path
import shutil
import uuid

from md2hwp.config.models import (
    FullConfig,
    StyleConfig,
    CharStyle,
    NumberingConfig,
    NumberFormat,
    TableStyle,
)
from md2hwp.config.loader import ConfigLoader
from md2hwp.normalizer import normalize_markdown
from md2hwp.parser.md_parser import parse_markdown
from md2hwp.parser.ast_nodes import Heading, Paragraph, Table, OrderedList
from md2hwp.converter.numbering import format_number


FIXTURE_DIR = Path(__file__).parent / "fixtures"


# ── Config 테스트 ──────────────────────────


class TestConfig:
    def test_default_config(self):
        config = FullConfig()
        assert config.style.body.font_name == "휴먼명조"
        assert config.style.heading1.font_size == 16

    def test_char_style_validation(self):
        style = CharStyle(font_size=11, letter_spacing=-10, char_width=80)
        assert style.letter_spacing == -10
        assert style.char_width == 80

    def test_loader_list_presets(self):
        loader = ConfigLoader()
        styles = loader.list_style_presets()
        assert isinstance(styles, list)

    def test_loader_save_and_load_custom_presets(self):
        tmp_root = FIXTURE_DIR / f"_tmp_loader_{uuid.uuid4().hex}"
        try:
            loader = ConfigLoader(configs_dir=tmp_root)
            config = FullConfig()
            config.style.heading1.font_name = "테스트폰트"
            config.numbering.indent.per_level_spaces = 3
            config.table_templates.default_template = "default"
            config.table_templates.templates["default"] = TableStyle(
                name="default",
                display_name="기본표",
            )

            saved_style = loader.save_style_preset("내 스타일", config.style)
            saved_numbering = loader.save_numbering_preset("내 스타일", config.numbering)
            saved_table = loader.save_table_template("내 스타일", config.table_templates.templates["default"])

            assert saved_style == "내_스타일"
            assert saved_numbering == "내_스타일"
            assert saved_table == "내_스타일"

            assert "내_스타일" in loader.list_style_presets()
            assert "내_스타일" in loader.list_numbering_presets()
            assert "내_스타일" in loader.list_table_templates()

            loaded_style = loader.load_style_preset("내_스타일")
            loaded_numbering = loader.load_numbering_preset("내_스타일")
            loaded_table = loader.load_table_template("내_스타일")

            assert loaded_style.heading1.font_name == "테스트폰트"
            assert loaded_numbering.indent.per_level_spaces == 3
            assert loaded_table.name == "내_스타일"
            assert loaded_table.display_name == "기본표"
        finally:
            shutil.rmtree(tmp_root, ignore_errors=True)

    def test_loader_normalize_preset_name_validation(self):
        assert ConfigLoader.normalize_preset_name(" Team Preset 01 ") == "Team_Preset_01"
        assert ConfigLoader.normalize_preset_name("팀:공용/프리셋") == "팀_공용_프리셋"
        raised = False
        try:
            ConfigLoader.normalize_preset_name("   ")
        except ValueError:
            raised = True
        assert raised


# ── Normalizer 테스트 ──────────────────────────


class TestNormalizer:
    def test_fix_multiple_h1(self):
        md = "# Title 1\n\nSome content\n\n# Title 2\n\nMore content"
        result = normalize_markdown(md)
        h1_count = sum(1 for line in result.split("\n") if line.startswith("# "))
        assert h1_count == 1  # only one H1
        assert "## Title 2" in result

    def test_fix_skipped_levels(self):
        md = "# Title\n\n### Skipped\n\nContent"
        result = normalize_markdown(md)
        assert "## Skipped" in result  # H3 → H2

    def test_unify_list_bullets(self):
        md = "* item1\n+ item2\n- item3"
        result = normalize_markdown(md)
        lines = [l for l in result.split("\n") if l.strip()]
        for line in lines:
            assert line.strip().startswith("- ")

    def test_collapse_blank_lines(self):
        md = "line1\n\n\n\n\nline2"
        result = normalize_markdown(md)
        assert "\n\n\n" not in result

    def test_remove_empty_headings(self):
        md = "## \n\n## Real Heading\n\nContent"
        result = normalize_markdown(md)
        assert "## \n" not in result
        assert "## Real Heading" in result


# ── Parser 테스트 ──────────────────────────


class TestParser:
    def test_parse_heading(self):
        doc = parse_markdown("# Hello World")
        headings = [n for n in doc.children if isinstance(n, Heading)]
        assert len(headings) == 1
        assert headings[0].level == 1

    def test_parse_paragraph(self):
        doc = parse_markdown("This is a paragraph.")
        paras = [n for n in doc.children if isinstance(n, Paragraph)]
        assert len(paras) == 1

    def test_parse_table(self):
        md = "| A | B |\n|---|---|\n| 1 | 2 |"
        doc = parse_markdown(md)
        tables = [n for n in doc.children if isinstance(n, Table)]
        assert len(tables) == 1

    def test_parse_ordered_list(self):
        md = "1. First\n2. Second\n3. Third"
        doc = parse_markdown(md)
        lists = [n for n in doc.children if isinstance(n, OrderedList)]
        assert len(lists) == 1

    def test_parse_complex(self):
        md_file = FIXTURE_DIR / "sample_report.md"
        if md_file.exists():
            md_text = md_file.read_text(encoding="utf-8")
            doc = parse_markdown(md_text)
            assert len(doc.children) > 0


# ── Numbering 테스트 ──────────────────────────


class TestNumbering:
    def test_decimal_dot(self):
        assert format_number(1, NumberFormat.DECIMAL_DOT) == "1."
        assert format_number(3, NumberFormat.DECIMAL_DOT) == "3."

    def test_korean_ga(self):
        assert format_number(1, NumberFormat.KOREAN_GA_DOT) == "가."
        assert format_number(2, NumberFormat.KOREAN_GA_DOT) == "나."
        assert format_number(3, NumberFormat.KOREAN_GA_DOT) == "다."

    def test_paren_decimal(self):
        assert format_number(1, NumberFormat.PAREN_DECIMAL) == "(1)"

    def test_circled(self):
        assert format_number(1, NumberFormat.CIRCLED_DECIMAL) == "①"
        assert format_number(5, NumberFormat.CIRCLED_DECIMAL) == "⑤"

    def test_roman(self):
        assert format_number(1, NumberFormat.UPPER_ROMAN) == "I."
        assert format_number(4, NumberFormat.UPPER_ROMAN) == "IV."
