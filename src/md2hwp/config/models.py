"""Pydantic 모델: 스타일, 번호부여, 표, 문서규격, 템플릿, 메타데이터 설정"""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


# ──────────────────────────────────────────────
# 글자/문단 스타일
# ──────────────────────────────────────────────

class CharStyle(BaseModel):
    """개별 요소의 글자·문단 스타일."""
    font_name: str = "맑은 고딕"
    font_size: float = Field(default=11, ge=6, le=72, description="포인트(pt)")
    bold: bool = False
    italic: bool = False
    underline: bool = False
    color: str = Field(default="#000000", pattern=r"^#[0-9A-Fa-f]{6}$")
    letter_spacing: int = Field(default=0, ge=-50, le=50, description="자간(%)")
    char_width: int = Field(default=100, ge=50, le=200, description="장평(%)")
    line_spacing: int = Field(default=160, ge=100, le=300, description="줄간격(%)")
    space_before: float = Field(default=0, ge=0, description="문단 위 간격(pt)")
    space_after: float = Field(default=0, ge=0, description="문단 아래 간격(pt)")
    left_indent: float = Field(default=0, ge=0, description="왼쪽 들여쓰기(mm)")
    background_color: Optional[str] = Field(
        default=None, pattern=r"^#[0-9A-Fa-f]{6}$"
    )
    align: str = Field(default="left", pattern=r"^(left|center|right|justify)$")


class StyleConfig(BaseModel):
    """마크다운 요소별 스타일 매핑."""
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
        font_name="휴먼명조", font_size=10, bold=True, italic=True,
        space_before=4, space_after=2,
    )
    body: CharStyle = CharStyle(
        font_name="휴먼명조", font_size=11, letter_spacing=-2,
        char_width=95, line_spacing=160, space_after=4,
    )
    code_inline: CharStyle = CharStyle(
        font_name="D2Coding", font_size=10, background_color="#F0F0F0"
    )
    code_block: CharStyle = CharStyle(
        font_name="D2Coding", font_size=9, line_spacing=130,
        background_color="#F5F5F5",
    )
    blockquote: CharStyle = CharStyle(
        font_name="휴먼명조", font_size=11, italic=True, left_indent=10,
        color="#555555",
    )
    table_header: CharStyle = CharStyle(
        font_name="한컴돋움", font_size=10, bold=True, align="center"
    )
    table_body: CharStyle = CharStyle(
        font_name="한컴돋움", font_size=10
    )
    caption: CharStyle = CharStyle(
        font_name="휴먼명조", font_size=9, italic=True, align="center"
    )


# ──────────────────────────────────────────────
# 번호 부여
# ──────────────────────────────────────────────

class NumberFormat(str, Enum):
    DECIMAL_DOT = "decimal_dot"              # 1. 2. 3.
    KOREAN_GA_DOT = "korean_ga_dot"          # 가. 나. 다.
    PAREN_DECIMAL = "paren_decimal"          # (1) (2) (3)
    PAREN_KOREAN_GA = "paren_korean_ga"      # (가) (나) (다)
    DECIMAL_PAREN = "decimal_paren"          # 1) 2) 3)
    KOREAN_GA_PAREN = "korean_ga_paren"      # 가) 나) 다)
    CIRCLED_DECIMAL = "circled_decimal"      # ① ② ③
    LOWER_ALPHA = "lower_alpha"              # a. b. c.
    UPPER_ALPHA = "upper_alpha"              # A. B. C.
    LOWER_ROMAN = "lower_roman"              # i. ii. iii.
    UPPER_ROMAN = "upper_roman"              # I. II. III.
    BULLET_HYPHEN = "bullet_hyphen"          # -
    BULLET_DOT = "bullet_dot"               # ·
    BULLET_ARROW = "bullet_arrow"            # ▶


class NumberingLevel(BaseModel):
    """단일 레벨 번호 형식."""
    level: int = Field(ge=1, le=10)
    format: NumberFormat = NumberFormat.DECIMAL_DOT
    start: int = Field(default=1, ge=0)


class IndentConfig(BaseModel):
    """번호 들여쓰기 설정."""
    per_level_mm: float = Field(default=5.0, ge=0, le=30, description="레벨당 들여쓰기(mm)")
    content_gap_mm: float = Field(default=2.0, ge=0, le=10, description="번호와 내용 사이 간격(mm)")


class NumberingConfig(BaseModel):
    """전체 번호 부여 설정."""
    preset_name: str = "korean_official"
    levels: list[NumberingLevel] = Field(default_factory=lambda: [
        NumberingLevel(level=1, format=NumberFormat.DECIMAL_DOT),
        NumberingLevel(level=2, format=NumberFormat.KOREAN_GA_DOT),
        NumberingLevel(level=3, format=NumberFormat.PAREN_DECIMAL),
        NumberingLevel(level=4, format=NumberFormat.PAREN_KOREAN_GA),
        NumberingLevel(level=5, format=NumberFormat.DECIMAL_PAREN),
        NumberingLevel(level=6, format=NumberFormat.KOREAN_GA_PAREN),
        NumberingLevel(level=7, format=NumberFormat.CIRCLED_DECIMAL),
    ])
    indent: IndentConfig = IndentConfig()


# ──────────────────────────────────────────────
# 표 템플릿
# ──────────────────────────────────────────────

class BorderStyle(BaseModel):
    """표 테두리 스타일."""
    type: str = Field(default="solid", pattern=r"^(solid|dashed|dotted|double|none)$")
    width: float = Field(default=0.5, ge=0, le=5, description="선 두께(pt)")
    color: str = Field(default="#000000", pattern=r"^#[0-9A-Fa-f]{6}$")


class TableCellStyle(BaseModel):
    """표 셀 스타일."""
    background_color: str = Field(default="#FFFFFF", pattern=r"^(#[0-9A-Fa-f]{6}|transparent)$")
    font_color: str = Field(default="#000000", pattern=r"^#[0-9A-Fa-f]{6}$")
    bold: bool = False
    align: str = Field(default="left", pattern=r"^(left|center|right)$")
    border_bottom: Optional[BorderStyle] = None


class TableStyle(BaseModel):
    """단일 표 템플릿."""
    name: str
    display_name: str = ""
    header_style: TableCellStyle = TableCellStyle(
        background_color="#4472C4", font_color="#FFFFFF", bold=True, align="center"
    )
    body_style: TableCellStyle = TableCellStyle()
    border_style: BorderStyle = BorderStyle()
    alternate_row_color: Optional[str] = Field(
        default=None, pattern=r"^#[0-9A-Fa-f]{6}$"
    )


class TableTemplateConfig(BaseModel):
    """표 템플릿 모음."""
    templates: dict[str, TableStyle] = Field(default_factory=dict)
    default_template: str = "default"


# ──────────────────────────────────────────────
# 문서 규격 (여백/머릿말/꼬릿말)
# ──────────────────────────────────────────────

class PaperSize(BaseModel):
    """용지 크기."""
    type: str = Field(default="A4", pattern=r"^(A4|B5|Letter|Legal)$")
    width_mm: float = 210
    height_mm: float = 297
    orientation: str = Field(default="portrait", pattern=r"^(portrait|landscape)$")


class Margins(BaseModel):
    """여백 (mm)."""
    top: float = Field(default=30, ge=0, le=100)
    bottom: float = Field(default=15, ge=0, le=100)
    left: float = Field(default=20, ge=0, le=100)
    right: float = Field(default=15, ge=0, le=100)
    header: float = Field(default=10, ge=0, le=50)
    footer: float = Field(default=10, ge=0, le=50)
    gutter: float = Field(default=0, ge=0, le=50)


class HeaderFooterConfig(BaseModel):
    """머릿말/꼬릿말."""
    enabled: bool = True
    text: str = ""
    font_name: str = "맑은 고딕"
    font_size: float = 9
    align: str = Field(default="center", pattern=r"^(left|center|right)$")


class PageNumberConfig(BaseModel):
    """페이지 번호."""
    enabled: bool = True
    format: str = "decimal"
    start_from: int = 1
    position: str = Field(
        default="footer_center",
        pattern=r"^(header_left|header_center|header_right|footer_left|footer_center|footer_right)$",
    )


class DocumentLayoutConfig(BaseModel):
    """전체 문서 규격."""
    paper_size: PaperSize = PaperSize()
    margins: Margins = Margins()
    header: HeaderFooterConfig = HeaderFooterConfig()
    footer: HeaderFooterConfig = HeaderFooterConfig(text="- {page} -")
    page_numbering: PageNumberConfig = PageNumberConfig()


# ──────────────────────────────────────────────
# 보고서 템플릿
# ──────────────────────────────────────────────

class CoverPageConfig(BaseModel):
    """표지 설정."""
    enabled: bool = True
    fields: list[str] = Field(default_factory=lambda: [
        "보고서 제목", "작성일", "작성자", "부서", "보고대상"
    ])


class TocConfig(BaseModel):
    """목차 설정."""
    enabled: bool = True
    depth: int = Field(default=3, ge=1, le=6)


class ReportTemplateConfig(BaseModel):
    """보고서 유형 템플릿."""
    name: str
    display_name: str = ""
    sections: list[str] = Field(default_factory=lambda: ["표지", "목차", "본문"])
    cover_page: CoverPageConfig = CoverPageConfig()
    toc: TocConfig = TocConfig()
    fixed_fields: list[str] = Field(default_factory=list)
    ending_mark: str = "끝."
    default_style_preset: str = "formal_report"


# ──────────────────────────────────────────────
# 메타데이터
# ──────────────────────────────────────────────

class MetadataConfig(BaseModel):
    """문서 메타데이터."""
    title: str = ""
    author: str = ""
    department: str = ""
    date: str = "auto"
    date_format: str = "YYYY. M. D."
    classification: str = "일반"


# ──────────────────────────────────────────────
# 통합 설정
# ──────────────────────────────────────────────

class ConversionMode(str, Enum):
    SINGLE = "single"
    BATCH = "batch"
    MERGE = "merge"


class FullConfig(BaseModel):
    """모든 설정을 통합하는 최상위 모델."""
    style: StyleConfig = StyleConfig()
    numbering: NumberingConfig = NumberingConfig()
    table_templates: TableTemplateConfig = TableTemplateConfig()
    document_layout: DocumentLayoutConfig = DocumentLayoutConfig()
    report_template: Optional[ReportTemplateConfig] = None
    metadata: MetadataConfig = MetadataConfig()
    conversion_mode: ConversionMode = ConversionMode.SINGLE
