"""전체 마크다운 구조 분석 및 정규화.

heading_fixer + list_normalizer를 조합하고 추가 정리.
"""

from __future__ import annotations

import re

from md2hwp.normalizer.heading_fixer import fix_headings
from md2hwp.normalizer.list_normalizer import normalize_lists


def normalize_markdown(md_text: str) -> str:
    """AI 생성 마크다운을 보고서용으로 정규화.

    처리 순서:
    1. 불필요 수평선 제거
    2. 연속 빈 줄 축소
    3. 제목 보정
    4. 리스트 통일
    """
    text = md_text
    text = _remove_excessive_hr(text)
    text = _collapse_blank_lines(text)
    text = fix_headings(text)
    text = normalize_lists(text)
    text = _strip_trailing_whitespace(text)
    return text


def _remove_excessive_hr(md_text: str) -> str:
    """연속 수평선(---, ***, ___) 제거. 2개 이상 연속이면 1개로."""
    hr_re = re.compile(r"^[\s]*([-*_])\1{2,}\s*$")
    lines = md_text.split("\n")
    result: list[str] = []
    prev_was_hr = False

    for line in lines:
        if hr_re.match(line):
            if not prev_was_hr:
                result.append("---")
                prev_was_hr = True
        else:
            prev_was_hr = False
            result.append(line)
    return "\n".join(result)


def _collapse_blank_lines(md_text: str) -> str:
    """연속 빈 줄을 최대 1줄로 축소."""
    return re.sub(r"\n{3,}", "\n\n", md_text)


def _strip_trailing_whitespace(md_text: str) -> str:
    """각 줄의 후행 공백 제거."""
    lines = md_text.split("\n")
    return "\n".join(line.rstrip() for line in lines)
