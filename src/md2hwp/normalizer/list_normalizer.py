"""리스트 기호 통일 모듈.

AI 생성 마크다운의 리스트 기호 혼용 (-, *, +) 을 통일하고,
번호 리스트의 연번을 재정렬.
행정 기호가 텍스트 내에 포함된 경우 들여쓰기 depth를 자동 보정.
"""

from __future__ import annotations

import re

# 행정문서 위계 기호와 우선순위 (낮은 숫자 = 상위)
# □(1) > ○/ㅇ(2) > -(3) > ·(4) > ※(5)
_ADMIN_SYMBOL_RANK: dict[str, int] = {
    "□": 1,
    "○": 2,
    "ㅇ": 2,
    "-": 3,
    "·": 4,
    "•": 4,
    "※": 5,
}

# 리스트 항목 텍스트 앞에 행정 기호가 오는 패턴
# e.g. "- ㅇ 내용" → prefix="ㅇ", "- □ 제목" → prefix="□"
_INLINE_ADMIN_SYMBOL_RE = re.compile(
    r"^([\s]*)[-*+]\s+(□|○|ㅇ|-|·|•|※)\s+"
)
_BULLET_RE = re.compile(r"^(\s*)([*+\-])\s+(.*)$")
_OL_RE = re.compile(r"^(\s*)\d+\.\s+(.*)$")


def normalize_lists(md_text: str, bullet_char: str = "-") -> str:
    """리스트 기호를 통일하고 번호를 재정렬.

    Args:
        md_text: 원본 마크다운
        bullet_char: 통일할 비순서 리스트 기호 (기본 '-')

    Returns:
        정규화된 마크다운
    """
    lines = md_text.split("\n")
    lines = _fix_inline_admin_symbol_depth(lines, bullet_char)
    lines = _unify_bullet_chars(lines, bullet_char)
    lines = _renumber_ordered_lists(lines)
    return "\n".join(lines)


def _fix_inline_admin_symbol_depth(lines: list[str], bullet_char: str) -> list[str]:
    """텍스트 내 행정 기호를 감지해 들여쓰기 depth를 자동 보정.

    AI가 생성한 마크다운에서 들여쓰기 대신 기호로 위계를 표현한 경우를 처리.
    예: 같은 depth(- )로 작성했지만 기호로 위계를 나타낸 경우
        "- □ 대제목"  → 그대로 (rank 1, depth 0)
        "- ㅇ 중제목" → 들여쓰기 추가 (rank 2, depth 2)
        "- - 소항목"  → 들여쓰기 추가 (rank 3, depth 4)

    동작 조건:
    - 연속된 리스트 항목들 중 일부가 행정 기호를 포함
    - 블록 전체에서 기호 패턴이 과반수(50% 이상) 이상 감지될 때만 적용
      (일반 텍스트 내 기호와 혼동 방지)
    """
    result = list(lines)
    i = 0
    while i < len(lines):
        # 리스트 블록 경계 감지
        if not _BULLET_RE.match(lines[i]) and not _OL_RE.match(lines[i]):
            i += 1
            continue

        # 연속 리스트 블록 수집
        block_start = i
        while i < len(lines) and (
            _BULLET_RE.match(lines[i])
            or _OL_RE.match(lines[i])
            or lines[i].strip() == ""
        ):
            i += 1
        block_end = i

        block = lines[block_start:block_end]
        patched = _try_fix_block_symbol_depth(block, bullet_char)
        result[block_start:block_end] = patched

    return result


def _try_fix_block_symbol_depth(block: list[str], bullet_char: str) -> list[str]:
    """블록 내에서 inline 행정 기호를 감지하고 depth 보정 시도."""
    # 행정 기호 포함 항목 비율 확인
    bullet_lines = [l for l in block if _BULLET_RE.match(l)]
    if not bullet_lines:
        return block

    symbol_lines = [l for l in bullet_lines if _INLINE_ADMIN_SYMBOL_RE.match(l)]
    ratio = len(symbol_lines) / len(bullet_lines)
    # 절반 미만이면 의도적 기호 위계 사용이 아닌 것으로 판단 → 수정 안 함
    if ratio < 0.5:
        return block

    # 블록 내 등장 기호의 최소 rank(=최상위 기호) 파악
    ranks_in_block: list[int] = []
    for line in bullet_lines:
        m = _INLINE_ADMIN_SYMBOL_RE.match(line)
        if m:
            sym = m.group(2)
            ranks_in_block.append(_ADMIN_SYMBOL_RANK.get(sym, 99))

    if not ranks_in_block:
        return block

    min_rank = min(ranks_in_block)
    indent_unit = "  "  # 2칸 기준

    result: list[str] = []
    for line in block:
        m = _BULLET_RE.match(line)
        if not m:
            result.append(line)
            continue

        existing_indent = m.group(1)
        content = m.group(3)

        sym_m = re.match(r"^(□|○|ㅇ|-|·|•|※)\s+", content)
        if sym_m:
            sym = sym_m.group(1)
            rank = _ADMIN_SYMBOL_RANK.get(sym, 99)
            # 상위 기호 대비 상대 depth 계산 (rank 차이 1당 2칸 들여쓰기)
            relative_depth = rank - min_rank
            new_indent = existing_indent + indent_unit * relative_depth
            # 기호는 텍스트에서 제거하지 않음 — engine C 단계에서 처리
            result.append(f"{new_indent}{bullet_char} {content}")
        else:
            result.append(line)

    return result


def _unify_bullet_chars(lines: list[str], char: str) -> list[str]:
    """비순서 리스트의 기호를 통일."""
    result: list[str] = []
    for line in lines:
        m = _BULLET_RE.match(line)
        if m:
            indent = m.group(1)
            content = m.group(3)
            result.append(f"{indent}{char} {content}")
        else:
            result.append(line)
    return result


def _renumber_ordered_lists(lines: list[str]) -> list[str]:
    """순서 리스트의 번호를 연속 재정렬."""
    result: list[str] = []
    counters: dict[int, int] = {}  # indent_level -> current_number

    for line in lines:
        m = _OL_RE.match(line)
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
            if line.strip() != "" and not _OL_RE.match(line):
                counters.clear()
            result.append(line)
    return result
