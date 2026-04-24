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
    3. 표 정규화 (들여쓰기 제거, 빈 줄 제거)
    4. 제목 보정
    5. 리스트 통일
    """
    text = md_text
    text = _remove_excessive_hr(text)
    text = _collapse_blank_lines(text)
    text = _normalize_tables(text)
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


def _normalize_tables(md_text: str) -> str:
    """표 행의 들여쓰기 제거 및 표 내부 빈 줄 제거.

    CommonMark 파서는 들여쓰기된 표 행을 코드 블록으로, 빈 줄로 분리된
    표 행을 단락으로 처리한다. 이를 방지하기 위해 표 블록을 감지해서
    각 행의 선행 공백을 제거하고 내부 빈 줄을 삭제한다.
    """
    table_row_re = re.compile(r"^\s*\|")
    lines = md_text.split("\n")
    result: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if table_row_re.match(line):
            # 표 블록 시작: 연속된 표 행(빈 줄 포함)을 모두 수집
            block: list[str] = []
            j = i
            while j < len(lines):
                if table_row_re.match(lines[j]):
                    block.append(lines[j].lstrip())
                    j += 1
                elif lines[j].strip() == "":
                    # 빈 줄 다음에 표 행이 이어지면 표 내부 빈 줄로 간주해 건너뜀
                    if j + 1 < len(lines) and table_row_re.match(lines[j + 1]):
                        j += 1
                    else:
                        break
                else:
                    break
            result.extend(block)
            i = j
        else:
            result.append(line)
            i += 1
    return "\n".join(result)


def _strip_trailing_whitespace(md_text: str) -> str:
    """각 줄의 후행 공백 제거."""
    lines = md_text.split("\n")
    return "\n".join(line.rstrip() for line in lines)
