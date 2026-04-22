"""리스트 기호 통일 모듈.

AI 생성 마크다운의 리스트 기호 혼용 (-, *, +) 을 통일하고,
번호 리스트의 연번을 재정렬.
"""

from __future__ import annotations

import re


def normalize_lists(md_text: str, bullet_char: str = "-") -> str:
    """리스트 기호를 통일하고 번호를 재정렬.

    Args:
        md_text: 원본 마크다운
        bullet_char: 통일할 비순서 리스트 기호 (기본 '-')

    Returns:
        정규화된 마크다운
    """
    lines = md_text.split("\n")
    lines = _unify_bullet_chars(lines, bullet_char)
    lines = _renumber_ordered_lists(lines)
    return "\n".join(lines)


def _unify_bullet_chars(lines: list[str], char: str) -> list[str]:
    """비순서 리스트의 기호를 통일."""
    bullet_re = re.compile(r"^(\s*)([*+\-])\s+(.*)$")
    result: list[str] = []

    for line in lines:
        m = bullet_re.match(line)
        if m:
            indent = m.group(1)
            content = m.group(3)
            result.append(f"{indent}{char} {content}")
        else:
            result.append(line)
    return result


def _renumber_ordered_lists(lines: list[str]) -> list[str]:
    """순서 리스트의 번호를 연속 재정렬."""
    ol_re = re.compile(r"^(\s*)\d+\.\s+(.*)$")
    result: list[str] = []
    counters: dict[int, int] = {}  # indent_level -> current_number

    for line in lines:
        m = ol_re.match(line)
        if m:
            indent = m.group(1)
            content = m.group(2)
            indent_level = len(indent)

            # 더 깊은 들여쓰기의 카운터 리셋
            to_remove = [k for k in counters if k > indent_level]
            for k in to_remove:
                del counters[k]

            counters[indent_level] = counters.get(indent_level, 0) + 1
            result.append(f"{indent}{counters[indent_level]}. {content}")
        else:
            # 비리스트 줄이면 모든 카운터 리셋
            if line.strip() != "":
                ol_continue = ol_re.match(line)
                if not ol_continue:
                    counters.clear()
            result.append(line)
    return result
