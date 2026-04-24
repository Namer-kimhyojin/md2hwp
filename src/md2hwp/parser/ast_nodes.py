"""내부 AST 노드 정의.

마크다운 파서 출력을 HWPX 변환기가 소비하는 중간 표현.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class AstNode:
    """AST 노드 기본 클래스."""
    children: list[AstNode] = field(default_factory=list)


# ── 문서 ──────────────────────────────

@dataclass
class Document(AstNode):
    """문서 전체."""
    pass


# ── 블록 요소 ──────────────────────────

@dataclass
class Heading(AstNode):
    """제목 (h1~h6)."""
    level: int = 1


@dataclass
class Paragraph(AstNode):
    """일반 문단."""
    pass


@dataclass
class CodeBlock(AstNode):
    """코드 블록."""
    language: str = ""
    content: str = ""


@dataclass
class BlockQuote(AstNode):
    """인용문."""
    pass


@dataclass
class OrderedList(AstNode):
    """순서 리스트."""
    start: int = 1
    marker: str = "."  # "." or ")" — the list marker character from source


@dataclass
class UnorderedList(AstNode):
    """비순서 리스트."""
    pass


@dataclass
class ListItem(AstNode):
    """리스트 항목."""
    pass


@dataclass
class Table(AstNode):
    """표."""
    alignments: list[str] = field(default_factory=list)  # "left"/"center"/"right"/""


@dataclass
class TableRow(AstNode):
    """표 행."""
    is_header: bool = False


@dataclass
class TableCell(AstNode):
    """표 셀."""
    align: str = ""


@dataclass
class HorizontalRule(AstNode):
    """수평선."""
    pass


@dataclass
class Image(AstNode):
    """이미지."""
    src: str = ""
    alt: str = ""
    title: str = ""


# ── 인라인 요소 ──────────────────────────

@dataclass
class TextRun(AstNode):
    """일반 텍스트."""
    text: str = ""


@dataclass
class Bold(AstNode):
    """굵게."""
    pass


@dataclass
class Italic(AstNode):
    """기울임."""
    pass


@dataclass
class Code(AstNode):
    """인라인 코드."""
    content: str = ""


@dataclass
class Link(AstNode):
    """링크."""
    href: str = ""
    title: str = ""


@dataclass
class SoftBreak(AstNode):
    """줄바꿈 (soft)."""
    pass


@dataclass
class HardBreak(AstNode):
    """줄바꿈 (hard)."""
    pass
