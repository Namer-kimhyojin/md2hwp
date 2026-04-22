"""번호 부여 유틸리티.

NumberFormat 열거형에 따라 숫자를 생성 형식 문자열로 변환.
"""

from __future__ import annotations

from md2hwp.config.models import NumberFormat

# 한글 가나다 시퀀스
_KOREAN_GA = "가나다라마바사아자차카타파하"
# 원문자 시퀀스
_CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳"


def format_number(n: int, fmt: NumberFormat) -> str:
    """숫자 n을 지정된 형식으로 변환.

    Args:
        n: 1부터 시작하는 순번
        fmt: 번호 형식

    Returns:
        형식화된 문자열 (예: "1.", "가.", "(1)")
    """
    match fmt:
        case NumberFormat.DECIMAL_DOT:
            return f"{n}."
        case NumberFormat.KOREAN_GA_DOT:
            return f"{_korean_ga(n)}."
        case NumberFormat.PAREN_DECIMAL:
            return f"({n})"
        case NumberFormat.PAREN_KOREAN_GA:
            return f"({_korean_ga(n)})"
        case NumberFormat.DECIMAL_PAREN:
            return f"{n})"
        case NumberFormat.KOREAN_GA_PAREN:
            return f"{_korean_ga(n)})"
        case NumberFormat.CIRCLED_DECIMAL:
            return _circled(n)
        case NumberFormat.LOWER_ALPHA:
            return f"{_lower_alpha(n)}."
        case NumberFormat.UPPER_ALPHA:
            return f"{_lower_alpha(n).upper()}."
        case NumberFormat.LOWER_ROMAN:
            return f"{_to_roman(n).lower()}."
        case NumberFormat.UPPER_ROMAN:
            return f"{_to_roman(n)}."
        case NumberFormat.BULLET_HYPHEN:
            return "-"
        case NumberFormat.BULLET_DOT:
            return "·"
        case NumberFormat.BULLET_ARROW:
            return "▶"
        case _:
            return f"{n}."


def _korean_ga(n: int) -> str:
    """숫자를 한글 가나다로 변환."""
    idx = (n - 1) % len(_KOREAN_GA)
    return _KOREAN_GA[idx]


def _circled(n: int) -> str:
    """숫자를 원문자로 변환."""
    if 1 <= n <= len(_CIRCLED):
        return _CIRCLED[n - 1]
    return f"({n})"


def _lower_alpha(n: int) -> str:
    """숫자를 알파벳으로 변환."""
    if 1 <= n <= 26:
        return chr(ord("a") + n - 1)
    return str(n)


def _to_roman(n: int) -> str:
    """아라비아 숫자를 로마 숫자로 변환."""
    vals = [1000, 900, 500, 400, 100, 90, 50, 40, 10, 9, 5, 4, 1]
    syms = ["M", "CM", "D", "CD", "C", "XC", "L", "XL", "X", "IX", "V", "IV", "I"]
    result = ""
    for v, s in zip(vals, syms):
        while n >= v:
            result += s
            n -= v
    return result
