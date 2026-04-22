"""Report template AST builder."""

from __future__ import annotations

import re
from datetime import date

from md2hwp.config.models import FullConfig, ReportTemplateConfig
from md2hwp.parser.ast_nodes import (
    Bold,
    Document,
    Heading,
    HorizontalRule,
    Paragraph,
    TextRun,
)


class ReportBuilder:
    """Builds a full report AST from template + parsed markdown body."""

    def __init__(self, config: FullConfig):
        self.config = config

    def build_report_ast(self, body_ast: Document) -> Document:
        """Compose report sections from template settings."""
        template = self.config.report_template
        if not template:
            return body_ast

        full_doc = Document()
        for section in template.sections:
            kind = self._normalize(section)
            if kind in {"\ud45c\uc9c0", "cover", "titlepage"} and template.cover_page.enabled:
                self._extend_doc(full_doc, self._create_cover_page(template))
            elif kind in {"\ubaa9\ucc28", "toc", "tableofcontents"} and template.toc.enabled:
                self._extend_doc(full_doc, self._create_toc_placeholder(template))
            elif kind in {"\ubcf8\ubb38", "body", "content"}:
                self._extend_doc(full_doc, self._create_body_section(template, body_ast))
            elif kind in {"\ubd80\ub85d", "appendix"}:
                self._extend_doc(full_doc, self._create_appendix_placeholder())
            else:
                self._extend_doc(full_doc, self._create_named_section(section))

        if not full_doc.children:
            full_doc.children.extend(body_ast.children)
        return full_doc

    def _create_cover_page(self, template: ReportTemplateConfig) -> Document:
        doc = Document()
        title = self.config.metadata.title or "\ubcf4\uace0\uc11c \uc81c\ubaa9"
        doc.children.append(self._heading(title, level=1))

        for field in template.cover_page.fields:
            label = f"{field}: "
            value = self._metadata_value(field)
            paragraph = Paragraph()
            paragraph.children.append(Bold(children=[TextRun(text=label)]))
            paragraph.children.append(TextRun(text=value))
            doc.children.append(paragraph)

        doc.children.append(HorizontalRule())
        return doc

    def _create_toc_placeholder(self, template: ReportTemplateConfig) -> Document:
        doc = Document()
        doc.children.append(self._heading("\ubaa9\ucc28", level=1))

        sections = template.sections or ["\ubcf8\ubb38"]
        for idx, section in enumerate(sections, start=1):
            doc.children.append(self._paragraph(self._strip_numbering(section)))

        if template.fixed_fields:
            doc.children.append(self._paragraph("-"))
            for idx, field in enumerate(template.fixed_fields, start=1):
                doc.children.append(self._paragraph(f"  - {self._strip_numbering(field)}"))

        doc.children.append(HorizontalRule())
        return doc

    def _create_body_section(self, template: ReportTemplateConfig, body_ast: Document) -> Document:
        return body_ast

    def _create_appendix_placeholder(self) -> Document:
        doc = Document()
        doc.children.append(self._heading("\ubd80\ub85d", level=1))
        doc.children.append(self._paragraph("\ubd80\ub85d \ub0b4\uc6a9\uc744 \uc785\ub825\ud558\uc138\uc694."))
        return doc

    def _create_named_section(self, title: str) -> Document:
        doc = Document()
        doc.children.append(self._heading(title, level=1))
        return doc

    def _metadata_value(self, field_name: str) -> str:
        meta = self.config.metadata
        key = self._normalize(field_name)

        if key in {"\ubcf4\uace0\uc11c\uc81c\ubaa9", "title"}:
            return meta.title or "-"
        if key in {"\uc791\uc131\uc790", "author"}:
            return meta.author or "-"
        if key in {"\ubd80\uc11c", "department"}:
            return meta.department or "-"
        if key in {"\uc791\uc131\uc77c", "date"}:
            if meta.date == "auto" or not meta.date:
                return date.today().strftime("%Y. %m. %d.")
            return meta.date
        if key in {"\ubcf4\uace0\ub300\uc0c1", "target"}:
            return "\ub300\ub0b4 \ubcf4\uace0"
        return "-"

    @staticmethod
    def _normalize(text: str) -> str:
        compact = "".join(ch for ch in text.strip().lower() if ch not in {" ", "_", "-", ":"})
        return compact

    @staticmethod
    def _strip_numbering(text: str) -> str:
        cleaned = text.strip()
        patterns = [
            r"^\s*\[[^\]]+\]\s*",
            r"^\s*(?:\d+(?:\.\d+)*[.)]?|[가-힣]\.|[IVXLCDM]+\.|[A-Za-z]\.)\s+",
            r"^\s*(?:\d+\)|\([가-힣]\)|\([IVXLCDM]+\)|\([A-Za-z]\))\s+",
        ]
        for pattern in patterns:
            cleaned = re.sub(pattern, "", cleaned, flags=re.IGNORECASE)
        return cleaned

    @staticmethod
    def _heading(text: str, level: int) -> Heading:
        node = Heading(level=level)
        node.children.append(TextRun(text=text))
        return node

    @staticmethod
    def _paragraph(text: str) -> Paragraph:
        node = Paragraph()
        node.children.append(TextRun(text=text))
        return node

    @staticmethod
    def _extend_doc(target: Document, source: Document) -> None:
        target.children.extend(source.children)
