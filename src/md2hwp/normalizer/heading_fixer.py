"""제목 레벨 보정 모듈.

AI 생성 마크다운에서 흔히 발생하는 제목 문제를 자동 수정:
- 다중 H1 → 첫 번째만 유지, 나머지 H2 강등
- 레벨 건너뛰기 (H1 → H3) → 빠진 레벨 보정
- 빈 제목 → 제거
- 볼드 텍스트를 제목으로 승격 (단락 전체가 **볼드**인 경우)
"""

from __future__ import annotations

import re


def fix_headings(md_text: str) -> str:
    """마크다운 텍스트의 제목 레벨을 보정.

    Args:
        md_text: 원본 마크다운 텍스트

    Returns:
        보정된 마크다운 텍스트
    """
    lines = md_text.split("\n")
    lines = _promote_bold_to_heading(lines)
    lines = _remove_empty_headings(lines)
    lines = _fix_multiple_h1(lines)
    lines = _fix_skipped_levels(lines)
    return "\n".join(lines)


def _promote_bold_to_heading(lines: list[str]) -> list[str]:
    """단독 볼드 라인을 제목으로 승격.

    **제목처럼 보이는 텍스트** 를 ## 제목 으로 변환.
    조건: 라인 전체가 **...**이고, 앞뒤가 빈 줄.
    """
    result: list[str] = []
    bold_pattern = re.compile(r"^\*\*(.+)\*\*\s*$")

    for i, line in enumerate(lines):
        m = bold_pattern.match(line.strip())
        if m:
            prev_blank = i == 0 or lines[i - 1].strip() == ""
            next_blank = i == len(lines) - 1 or lines[i + 1].strip() == ""
            if prev_blank and next_blank:
                result.append(f"## {m.group(1)}")
                continue
        result.append(line)
    return result


def _remove_empty_headings(lines: list[str]) -> list[str]:
    """내용 없는 제목 제거."""
    heading_re = re.compile(r"^(#{1,6})\s*$")
    return [line for line in lines if not heading_re.match(line)]


def _fix_multiple_h1(lines: list[str]) -> list[str]:
    """다중 H1을 첫 번째만 유지하고 나머지는 H2로 강등."""
    h1_re = re.compile(r"^#\s+(.+)$")
    found_first = False
    result: list[str] = []

    for line in lines:
        m = h1_re.match(line)
        if m:
            if not found_first:
                found_first = True
                result.append(line)
            else:
                result.append(f"## {m.group(1)}")
        else:
            result.append(line)
    return result


def _fix_skipped_levels(lines: list[str]) -> list[str]:
    """제목 레벨 건너뛰기 보정.

    예: H1 → H3 → H1 다음에 H3이 오면 H2로 조정.
    현재 레벨과 이전 최대 레벨의 차이가 1보다 크면 보정.
    """
    heading_re = re.compile(r"^(#{1,6})\s+(.+)$")
    result: list[str] = []
    prev_level = 0

    for line in lines:
        m = heading_re.match(line)
        if m:
            current_level = len(m.group(1))
            title = m.group(2)
            if prev_level > 0 and current_level > prev_level + 1:
                adjusted = prev_level + 1
                result.append(f"{'#' * adjusted} {title}")
                prev_level = adjusted
            else:
                result.append(line)
                prev_level = current_level
        else:
            result.append(line)
    return result
