"""Pydantic models for style, numbering, table, and document configuration."""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class CharStyle(BaseModel):
    """Character and paragraph style."""

    font_name: str = "맑은 고딕"
    font_size: float = Field(default=11, ge=6, le=72, description="Point size (pt)")
    bold: bool = False
    italic: bool = False
    underline: bool = False
    color: str = Field(default="#000000", pattern=r"^#[0-9A-Fa-f]{6}$")
    letter_spacing: int = Field(default=0, ge=-50, le=50, description="Letter spacing (%)")
    char_width: int = Field(default=100, ge=50, le=200, description="Character width (%)")
    line_spacing: int = Field(default=160, ge=100, le=300, description="Line spacing (%)")
    space_before: float = Field(default=0, ge=0, description="Paragraph space before (pt)")
    space_after: float = Field(default=0, ge=0, description="Paragraph space after (pt)")
    left_indent: float = Field(default=0, ge=0, description="Left indent (mm)")
    first_line_indent: float = Field(
        default=0,
        ge=-50,
        le=50,
        description="First-line indent (mm). Negative means hanging indent.",
    )
    background_color: Optional[str] = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")
    align: str = Field(default="left", pattern=r"^(left|center|right|justify)$")


class StyleConfig(BaseModel):
    """Markdown element style mapping."""

    heading1: CharStyle = CharStyle(
        font_name="HY견고딕", font_size=16, bold=True, space_before=20, space_after=10
    )
    heading2: CharStyle = CharStyle(
        font_name="HY중고딕", font_size=14, bold=True, space_before=16, space_after=8
    )
    heading3: CharStyle = CharStyle(
        font_name="휴먼명조", font_size=12, bold=True, space_before=12, space_after=6
    )
    heading4: CharStyle = CharStyle(
        font_name="휴먼명조", font_size=11, bold=True, space_before=8, space_after=4
    )
    heading5: CharStyle = CharStyle(
        font_name="휴먼명조", font_size=10.5, bold=True, space_before=6, space_after=3
    )
    heading6: CharStyle = CharStyle(
        font_name="휴먼명조", font_size=10, bold=True, italic=True, space_before=4, space_after=2
    )
    body: CharStyle = CharStyle(
        font_name="휴먼명조", font_size=11, letter_spacing=-2, char_width=95, line_spacing=160, space_after=4
    )
    body2: CharStyle = CharStyle(
        font_name="휴먼명조", font_size=10.5, letter_spacing=-2, char_width=95, line_spacing=160, space_after=4
    )
    body3: CharStyle = CharStyle(
        font_name="휴먼명조", font_size=10, letter_spacing=-2, char_width=95, line_spacing=160, space_after=4
    )
    body4: CharStyle = CharStyle(
        font_name="휴먼명조", font_size=9.5, letter_spacing=-2, char_width=95, line_spacing=160, space_after=4
    )
    code_inline: CharStyle = CharStyle(font_name="D2Coding", font_size=10, background_color="#F0F0F0")
    code_block: CharStyle = CharStyle(
        font_name="D2Coding", font_size=9, line_spacing=130, background_color="#F5F5F5"
    )
    blockquote: CharStyle = CharStyle(
        font_name="휴먼명조", font_size=11, italic=True, left_indent=10, color="#555555"
    )
    table_header: CharStyle = CharStyle(font_name="한컴돋움", font_size=10, bold=True, align="center")
    table_body: CharStyle = CharStyle(font_name="한컴돋움", font_size=10)
    caption: CharStyle = CharStyle(font_name="휴먼명조", font_size=9, italic=True, align="center")


class NumberFormat(str, Enum):
    DECIMAL_DOT = "decimal_dot"  # 1. 2. 3.
    KOREAN_GA_DOT = "korean_ga_dot"  # 가. 나. 다.
    PAREN_DECIMAL = "paren_decimal"  # (1) (2) (3)
    PAREN_KOREAN_GA = "paren_korean_ga"  # (가) (나) (다)
    DECIMAL_PAREN = "decimal_paren"  # 1) 2) 3)
    KOREAN_GA_PAREN = "korean_ga_paren"  # 가) 나) 다)
    CIRCLED_DECIMAL = "circled_decimal"  # ① ② ③
    LOWER_ALPHA = "lower_alpha"  # a. b. c.
    UPPER_ALPHA = "upper_alpha"  # A. B. C.
    LOWER_ROMAN = "lower_roman"  # i. ii. iii.
    UPPER_ROMAN = "upper_roman"  # I. II. III.
    BULLET_HYPHEN = "bullet_hyphen"  # -
    BULLET_DOT = "bullet_dot"  # ·
    BULLET_ARROW = "bullet_arrow"  # →


_BULLET_SYMBOL_DEFAULTS = ["-", "·", "◦", "▷", "▶", "→", "※", "○", "●", "■"]


class NumberingLevel(BaseModel):
    """Single numbering level format."""

    level: int = Field(ge=1, le=10)
    list_type: str = Field(
        default="auto",
        pattern=r"^(auto|ol|ul)$",
        description="목록 유형 강제: auto=소스 따름, ol=순서 목록 강제, ul=비순서 목록 강제",
    )
    format: NumberFormat = NumberFormat.DECIMAL_DOT
    start: int = Field(default=1, ge=0)
    bullet_symbol: str = Field(default="-", description="비순서 목록(UL)에 사용할 기호 (이 레벨)")
    use_as_body: bool = Field(default=False, description="이 레벨부터 본문 위계로 처리")
    space_before_mm: float = Field(default=0.0, ge=0, le=50, description="단락 앞 간격(mm)")
    space_after_mm: float = Field(default=4.0, ge=0, le=50, description="단락 뒤 간격(mm)")
    per_level_spaces: int = Field(default=2, ge=0, le=8, description="이 레벨의 들여쓰기 공백(칸)")
    apply_hanging_indent: bool = Field(default=False, description="이 레벨에 자동 내어쓰기 적용")
    per_level_mm: float = Field(default=0.0, ge=0, le=30, description="내어쓰기 레벨 간격(mm)")
    content_gap_mm: float = Field(default=0.0, ge=0, le=10, description="번호-본문 간격(mm)")


class IndentConfig(BaseModel):
    """Hierarchy indent configuration."""

    per_level_mm: float = Field(default=5.0, ge=0, le=30, description="Indent per level (mm)")
    per_level_spaces: int = Field(default=2, ge=0, le=8, description="Leading spaces per level")
    apply_hanging_indent: bool = Field(default=False, description="Apply automatic hanging indent")
    content_gap_mm: float = Field(default=0.0, ge=0, le=10, description="Gap between number and text (mm)")


class NumberingConfig(BaseModel):
    """Global numbering settings."""

    mode: str = Field(
        default="preserve",
        pattern=r"^(preserve|auto|outline)$",
        description="Keep source numbering (preserve), assign automatic numbering (auto), or use HWP outline styles (outline)",
    )
    indent_mode: str = Field(
        default="space",
        pattern=r"^(space|paragraph)$",
        description="Indentation method: space=leading whitespace characters, paragraph=paraPr leftMargin (mm)",
    )
    use_business_symbols: bool = Field(
        default=False,
        description="Use Korean business document symbols (□ ㅇ - ·) instead of numeric prefixes for headings/bullets",
    )
    levels: list[NumberingLevel] = Field(
        default_factory=lambda: [
            NumberingLevel(level=1, format=NumberFormat.DECIMAL_DOT, bullet_symbol="-"),
            NumberingLevel(level=2, format=NumberFormat.KOREAN_GA_DOT, bullet_symbol="·"),
            NumberingLevel(level=3, format=NumberFormat.PAREN_DECIMAL, bullet_symbol="◦"),
            NumberingLevel(level=4, format=NumberFormat.PAREN_KOREAN_GA, bullet_symbol="▷"),
            NumberingLevel(level=5, format=NumberFormat.DECIMAL_PAREN, bullet_symbol="→"),
            NumberingLevel(level=6, format=NumberFormat.KOREAN_GA_PAREN, bullet_symbol="※"),
            NumberingLevel(level=7, format=NumberFormat.CIRCLED_DECIMAL, bullet_symbol="○"),
        ]
    )
    indent: IndentConfig = IndentConfig()

    @property
    def body_level_start(self) -> Optional[int]:
        """가장 상위 use_as_body=True 레벨 반환. 없으면 None."""
        for lv in self.levels:
            if lv.use_as_body:
                return lv.level
        return None


class BorderStyle(BaseModel):
    """Table border style."""

    type: str = Field(default="solid", pattern=r"^(solid|dashed|dotted|double|none)$")
    width: float = Field(default=0.5, ge=0, le=5, description="Border width (pt)")
    color: str = Field(default="#000000", pattern=r"^#[0-9A-Fa-f]{6}$")


class TableCellStyle(BaseModel):
    """Table cell style."""

    background_color: str = Field(default="#FFFFFF", pattern=r"^(#[0-9A-Fa-f]{6}|transparent)$")
    font_color: str = Field(default="#000000", pattern=r"^#[0-9A-Fa-f]{6}$")
    bold: bool = False
    align: str = Field(default="left", pattern=r"^(left|center|right)$")
    vertical_align: str = Field(default="center", pattern=r"^(top|center|bottom)$")
    border_bottom: Optional[BorderStyle] = None


class TableStyle(BaseModel):
    """Single table template."""

    name: str
    display_name: Optional[str] = None
    fit_to_column: bool = True
    width_percent: int = Field(default=100, ge=30, le=100)
    fixed_width_mm: Optional[float] = Field(default=None, ge=30, le=400)
    table_align: str = Field(default="left", pattern=r"^(left|center|right)$")
    cell_padding_mm: float = Field(default=0.0, ge=0, le=10)
    header_row_height_mm: Optional[float] = Field(default=None, ge=3, le=80)
    body_row_height_mm: Optional[float] = Field(default=None, ge=3, le=80)
    header_style: TableCellStyle = TableCellStyle(
        background_color="#4472C4", font_color="#FFFFFF", bold=True, align="center"
    )
    body_style: TableCellStyle = TableCellStyle()
    border_style: BorderStyle = BorderStyle()
    outer_border_style: Optional[BorderStyle] = None
    inner_border_style: Optional[BorderStyle] = None
    hide_outer_side_borders: bool = Field(
        default=False,
        description="Outer left/right borders are hidden (transparent)",
    )
    alternate_row_color: Optional[str] = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")
    cell_single_line: bool = Field(
        default=False,
        description="Prevent line wrapping inside cells (lineWrap=KEEP_WORD_WRAP → BREAK forces wrap; use KEEP_WORD_WRAP to allow or subList lineWrap=BREAK_WORD_WRAP)",
    )
    repeat_header: bool = Field(
        default=False,
        description="Repeat header row on each page when table spans multiple pages",
    )
    page_break_by_cell: bool = Field(
        default=True,
        description="Allow page breaks between cells (pageBreak=CELL). False=pageBreak=PAGE",
    )
    treat_as_char: bool = Field(
        default=True,
        description="Treat table as inline character (treatAsChar=1). False=floating",
    )


class TableTemplateConfig(BaseModel):
    """Table template collection."""

    templates: dict[str, TableStyle] = Field(default_factory=dict)
    default_template: str = "default"


class PaperSize(BaseModel):
    """Paper size."""

    type: str = Field(default="A4", pattern=r"^(A3|A4|B5|Letter|Legal)$")
    width_mm: float = 210
    height_mm: float = 297
    orientation: str = Field(default="portrait", pattern=r"^(portrait|landscape)$")


class Margins(BaseModel):
    """Page margins in mm."""

    top: float = Field(default=30, ge=0, le=100)
    bottom: float = Field(default=15, ge=0, le=100)
    left: float = Field(default=20, ge=0, le=100)
    right: float = Field(default=15, ge=0, le=100)
    header: float = Field(default=10, ge=0, le=50)
    footer: float = Field(default=10, ge=0, le=50)
    gutter: float = Field(default=0, ge=0, le=50)


class HeaderFooterConfig(BaseModel):
    """Header/footer settings."""

    enabled: bool = True
    text: str = ""
    font_name: str = "맑은 고딕"
    font_size: float = 9
    align: str = Field(default="center", pattern=r"^(left|center|right)$")


class PageNumberConfig(BaseModel):
    """Page numbering settings."""

    enabled: bool = True
    format: str = "decimal"
    start_from: int = 1
    position: str = Field(
        default="footer_center",
        pattern=r"^(header_left|header_center|header_right|footer_left|footer_center|footer_right)$",
    )


class DocumentLayoutConfig(BaseModel):
    """Document layout settings."""

    paper_size: PaperSize = PaperSize()
    margins: Margins = Margins()
    header: HeaderFooterConfig = HeaderFooterConfig()
    footer: HeaderFooterConfig = HeaderFooterConfig(text="- {page} -")
    page_numbering: PageNumberConfig = PageNumberConfig()


class CoverPageConfig(BaseModel):
    """Cover page settings."""

    enabled: bool = True
    fields: list[str] = Field(default_factory=lambda: ["보고서 제목", "작성일", "작성자", "부서", "보고대상"])


class TocConfig(BaseModel):
    """Table-of-contents settings."""

    enabled: bool = False
    max_depth: int = Field(default=3, ge=1, le=6)
    depth: int = Field(default=3, ge=1, le=6)  # legacy alias kept for ReportTemplateConfig


class ReportTemplateConfig(BaseModel):
    """Report template configuration."""

    name: str
    sections: list[str] = Field(default_factory=lambda: ["표지", "목차", "본문"])
    cover_page: CoverPageConfig = CoverPageConfig()
    toc: TocConfig = TocConfig()
    fixed_fields: list[str] = Field(default_factory=list)
    ending_mark: str = "끝."
    default_style_preset: str = "formal_report"


class MetadataConfig(BaseModel):
    """Document metadata."""

    title: str = ""
    author: str = ""
    department: str = ""
    date: str = "auto"
    date_format: str = "YYYY. M. D."
    classification: str = "일반"


class ConversionMode(str, Enum):
    SINGLE = "single"
    BATCH = "batch"
    MERGE = "merge"


class FullConfig(BaseModel):
    """Root configuration."""

    style: StyleConfig = StyleConfig()
    numbering: NumberingConfig = NumberingConfig()
    table_templates: TableTemplateConfig = TableTemplateConfig()
    document_layout: DocumentLayoutConfig = DocumentLayoutConfig()
    report_template: Optional[ReportTemplateConfig] = None
    metadata: MetadataConfig = MetadataConfig()
    conversion_mode: ConversionMode = ConversionMode.SINGLE
    toc: TocConfig = TocConfig()
