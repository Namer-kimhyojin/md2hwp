"""markdown-it-py 기반 마크다운 → 내부 AST 변환.

CommonMark 호환 파서를 사용하여 마크다운을 토큰 스트림으로 변환하고,
이를 내부 AST 노드로 재구성.
"""

from __future__ import annotations

from markdown_it import MarkdownIt
from mdit_py_plugins.front_matter import front_matter_plugin

from md2hwp.parser.ast_nodes import (
    AstNode,
    Document,
    Heading,
    Paragraph,
    TextRun,
    Bold,
    Italic,
    Code,
    CodeBlock,
    BlockQuote,
    OrderedList,
    UnorderedList,
    ListItem,
    Table,
    TableRow,
    TableCell,
    HorizontalRule,
    Image,
    Link,
    SoftBreak,
    HardBreak,
)


def parse_markdown(md_text: str) -> Document:
    """마크다운 텍스트를 내부 AST Document로 변환.

    Args:
        md_text: 마크다운 텍스트

    Returns:
        Document AST 노드
    """
    md = MarkdownIt("commonmark", {"typographer": True})
    md.enable("table")
    front_matter_plugin(md)

    tokens = md.parse(md_text)
    doc = Document()
    _build_ast(tokens, doc)
    return doc


def _build_ast(tokens: list, parent: AstNode) -> None:
    """토큰 스트림을 재귀적으로 AST로 변환."""
    i = 0
    while i < len(tokens):
        token = tokens[i]
        t_type = token.type

        # ── 블록 요소 (open/close 쌍) ──
        if t_type == "heading_open":
            level = int(token.tag[1])  # h1 → 1
            node = Heading(level=level)
            i = _collect_children_until(tokens, i + 1, "heading_close", node)
            parent.children.append(node)

        elif t_type == "paragraph_open":
            node = Paragraph()
            i = _collect_children_until(tokens, i + 1, "paragraph_close", node)
            parent.children.append(node)

        elif t_type == "blockquote_open":
            node = BlockQuote()
            i = _collect_children_until(tokens, i + 1, "blockquote_close", node)
            parent.children.append(node)

        elif t_type == "ordered_list_open":
            start = token.attrGet("start") or 1
            marker = token.markup or "."
            node = OrderedList(start=int(start), marker=marker)
            i = _collect_children_until(tokens, i + 1, "ordered_list_close", node)
            parent.children.append(node)

        elif t_type == "bullet_list_open":
            node = UnorderedList()
            i = _collect_children_until(tokens, i + 1, "bullet_list_close", node)
            parent.children.append(node)

        elif t_type == "list_item_open":
            node = ListItem()
            i = _collect_children_until(tokens, i + 1, "list_item_close", node)
            parent.children.append(node)

        # ── 표 ──
        elif t_type == "table_open":
            node = Table()
            i = _collect_children_until(tokens, i + 1, "table_close", node)
            parent.children.append(node)

        elif t_type == "thead_open":
            i = _collect_table_section(tokens, i + 1, "thead_close", parent, is_header=True)

        elif t_type == "tbody_open":
            i = _collect_table_section(tokens, i + 1, "tbody_close", parent, is_header=False)

        elif t_type == "tr_open":
            node = TableRow()
            i = _collect_children_until(tokens, i + 1, "tr_close", node)
            parent.children.append(node)

        elif t_type == "th_open":
            align = token.attrGet("style") or ""
            align = _extract_align(align)
            node = TableCell(align=align)
            i = _collect_children_until(tokens, i + 1, "th_close", node)
            parent.children.append(node)

        elif t_type == "td_open":
            align = token.attrGet("style") or ""
            align = _extract_align(align)
            node = TableCell(align=align)
            i = _collect_children_until(tokens, i + 1, "td_close", node)
            parent.children.append(node)

        # ── 코드 블록 ──
        elif t_type == "fence" or t_type == "code_block":
            lang = getattr(token, "info", "") or ""
            node = CodeBlock(language=lang.strip(), content=token.content)
            parent.children.append(node)
            i += 1

        # ── 수평선 ──
        elif t_type == "hr":
            parent.children.append(HorizontalRule())
            i += 1

        # ── 인라인 ──
        elif t_type == "inline":
            if token.children:
                _build_inline(token.children, parent)
            i += 1

        # ── 기타 (front_matter 등) ──
        else:
            i += 1


def _collect_children_until(
    tokens: list, start: int, close_type: str, parent: AstNode
) -> int:
    """close_type 토큰을 만날 때까지 자식을 수집.

    Returns:
        close 토큰 다음 인덱스
    """
    i = start
    nesting = 1
    collected: list = []
    open_base = close_type.replace("_close", "_open")

    while i < len(tokens):
        t = tokens[i]
        if t.type == open_base and t.nesting == 1:
            nesting += 1
        elif t.type == close_type and t.nesting == -1:
            nesting -= 1
            if nesting == 0:
                _build_ast(collected, parent)
                return i + 1
        collected.append(t)
        i += 1

    # close를 못 찾은 경우 나머지 모두 처리
    _build_ast(collected, parent)
    return i


def _collect_table_section(
    tokens: list, start: int, close_type: str, parent: AstNode, is_header: bool
) -> int:
    """표 thead/tbody 섹션 처리."""
    i = start
    while i < len(tokens):
        t = tokens[i]
        if t.type == close_type:
            return i + 1
        if t.type == "tr_open":
            row = TableRow(is_header=is_header)
            i = _collect_children_until(tokens, i + 1, "tr_close", row)
            parent.children.append(row)
        else:
            i += 1
    return i


def _build_inline(tokens: list, parent: AstNode) -> None:
    """인라인 토큰을 AST 노드로 변환."""
    i = 0
    while i < len(tokens):
        t = tokens[i]

        if t.type == "text":
            parent.children.append(TextRun(text=t.content))
            i += 1

        elif t.type == "code_inline":
            parent.children.append(Code(content=t.content))
            i += 1

        elif t.type == "softbreak":
            parent.children.append(SoftBreak())
            i += 1

        elif t.type == "hardbreak":
            parent.children.append(HardBreak())
            i += 1

        elif t.type == "strong_open":
            node = Bold()
            i = _collect_inline_until(tokens, i + 1, "strong_close", node)
            parent.children.append(node)

        elif t.type == "em_open":
            node = Italic()
            i = _collect_inline_until(tokens, i + 1, "em_close", node)
            parent.children.append(node)

        elif t.type == "link_open":
            href = t.attrGet("href") or ""
            title = t.attrGet("title") or ""
            node = Link(href=href, title=title)
            i = _collect_inline_until(tokens, i + 1, "link_close", node)
            parent.children.append(node)

        elif t.type == "image":
            src = t.attrGet("src") or ""
            alt = t.attrGet("alt") or t.content or ""
            title = t.attrGet("title") or ""
            parent.children.append(Image(src=src, alt=alt, title=title))
            i += 1

        else:
            # 미지원 토큰은 텍스트로 처리
            if t.content:
                parent.children.append(TextRun(text=t.content))
            i += 1


def _collect_inline_until(
    tokens: list, start: int, close_type: str, parent: AstNode
) -> int:
    """인라인 close 토큰까지 자식 수집."""
    i = start
    while i < len(tokens):
        t = tokens[i]
        if t.type == close_type:
            return i + 1
        # 재귀 처리
        _build_inline(tokens[i : i + 1], parent)
        i += 1
    return i


def _extract_align(style_str: str) -> str:
    """CSS text-align 값 추출."""
    if "text-align:center" in style_str:
        return "center"
    if "text-align:right" in style_str:
        return "right"
    if "text-align:left" in style_str:
        return "left"
    return ""
