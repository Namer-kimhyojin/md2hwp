"""일괄/병합 변환 모듈.

3가지 변환 모드:
- 단일: 1 MD → 1 HWPX
- 일괄: 폴더 MD → 각각 HWPX
- 병합: 폴더 MD → 1 통합 HWPX
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

from md2hwp.config.models import FullConfig
from md2hwp.converter.engine import convert_md_to_hwpx, HwpxBuilder
from md2hwp.normalizer import normalize_markdown
from md2hwp.parser.md_parser import parse_markdown

logger = logging.getLogger(__name__)


def convert_single(
    input_path: Path,
    output_path: Optional[Path],
    config: FullConfig,
) -> Path:
    """단일 파일 변환: 1 MD → 1 HWPX.

    Args:
        input_path: 입력 MD 파일 경로
        output_path: 출력 HWPX 경로 (None이면 같은 위치에 .hwpx)
        config: 변환 설정

    Returns:
        생성된 HWPX 파일 경로
    """
    try:
        md_text = input_path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        logger.warning("인코딩 오류 (UTF-8 아님), latin-1로 재시도: %s", input_path)
        md_text = input_path.read_text(encoding="latin-1")
    if output_path is None:
        output_path = input_path.with_suffix(".hwpx")

    result = convert_md_to_hwpx(md_text, config, output_path, source_dir=input_path.parent)
    logger.info("단일 변환 완료: %s → %s", input_path, result)
    return result


def convert_batch(
    input_dir: Path,
    output_dir: Optional[Path],
    config: FullConfig,
    pattern: str = "*.md",
) -> list[Path]:
    """일괄 변환: 폴더 내 MD → 각각 HWPX.

    Args:
        input_dir: 입력 폴더 경로
        output_dir: 출력 폴더 경로 (None이면 입력 폴더)
        config: 변환 설정
        pattern: 파일 검색 패턴

    Returns:
        생성된 HWPX 파일 경로 목록
    """
    if output_dir is None:
        output_dir = input_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    md_files = sorted(input_dir.glob(pattern))
    if not md_files:
        logger.warning("변환할 MD 파일이 없습니다: %s", input_dir)
        return []

    results: list[Path] = []
    for md_file in md_files:
        out_path = output_dir / md_file.with_suffix(".hwpx").name
        try:
            result = convert_single(md_file, out_path, config)
            results.append(result)
        except Exception as e:
            logger.error("변환 실패 (%s): %s", md_file, e)

    logger.info("일괄 변환 완료: %d/%d 성공", len(results), len(md_files))
    return results


def convert_merge(
    input_dir: Path,
    output_path: Optional[Path],
    config: FullConfig,
    pattern: str = "*.md",
    sort_key: str = "name",
) -> Path:
    """병합 변환: 폴더 내 MD → 1 통합 HWPX.

    각 MD 파일이 새로운 섹션으로 구분됩니다.

    Args:
        input_dir: 입력 폴더 경로
        output_path: 출력 파일 경로
        config: 변환 설정
        pattern: 파일 검색 패턴
        sort_key: 정렬 기준 ("name" or "modified")

    Returns:
        생성된 HWPX 파일 경로
    """
    md_files = sorted(input_dir.glob(pattern))

    if sort_key == "modified":
        def _safe_mtime(p: Path) -> float:
            try:
                return p.stat().st_mtime
            except OSError:
                return 0.0
        md_files.sort(key=_safe_mtime)
    else:
        md_files.sort(key=lambda p: p.name)

    if not md_files:
        logger.warning("병합할 MD 파일이 없습니다: %s", input_dir)
        raise FileNotFoundError(f"MD 파일을 찾을 수 없습니다: {input_dir}")

    if output_path is None:
        output_path = input_dir / "merged_output.hwpx"

    # 모든 MD를 하나로 합치되, 파일별 구분 (수평선) 추가
    merged_parts: list[str] = []
    for md_file in md_files:
        try:
            md_text = md_file.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            logger.warning("인코딩 오류 (UTF-8 아님), latin-1로 재시도: %s", md_file)
            md_text = md_file.read_text(encoding="latin-1")
        normalized = normalize_markdown(md_text)
        merged_parts.append(normalized)

    # 구분선으로 파일 간 구분
    merged_text = "\n\n---\n\n".join(merged_parts)

    result = convert_md_to_hwpx(merged_text, config, output_path, source_dir=input_dir)
    logger.info(
        "병합 변환 완료: %d개 파일 → %s", len(md_files), result
    )
    return result
