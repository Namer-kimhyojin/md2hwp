"""CLI 진입점.

Usage:
    md2hwp convert input.md output.hwpx
    md2hwp batch ./input_dir ./output_dir
    md2hwp merge ./input_dir merged.hwpx
    md2hwp ui  (Streamlit 웹 UI 실행)
"""

from __future__ import annotations

import argparse
import sys
import logging
from pathlib import Path

from md2hwp.config.loader import ConfigLoader
from md2hwp.config.models import FullConfig


def main() -> None:
    """CLI 메인 함수."""
    parser = argparse.ArgumentParser(
        prog="md2hwp",
        description="AI 생성 마크다운 → 보고용 HWPX 변환기",
    )
    sub = parser.add_subparsers(dest="command", help="명령어")

    # convert (단일)
    p_convert = sub.add_parser("convert", help="단일 MD → HWPX 변환")
    p_convert.add_argument("input", type=Path, help="입력 MD 파일")
    p_convert.add_argument("output", type=Path, nargs="?", help="출력 HWPX 파일")
    p_convert.add_argument("--style", default="formal", help="스타일 프리셋")
    p_convert.add_argument("--numbering", default="official", help="번호부여 프리셋")
    p_convert.add_argument("--template", default=None, help="보고서 템플릿")
    p_convert.add_argument("--config", type=Path, default=None, help="사용자 설정 JSON")

    # batch (일괄)
    p_batch = sub.add_parser("batch", help="폴더 MD → 각각 HWPX")
    p_batch.add_argument("input_dir", type=Path, help="입력 폴더")
    p_batch.add_argument("output_dir", type=Path, nargs="?", help="출력 폴더")
    p_batch.add_argument("--style", default="formal")
    p_batch.add_argument("--config", type=Path, default=None)

    # merge (병합)
    p_merge = sub.add_parser("merge", help="폴더 MD → 1 HWPX")
    p_merge.add_argument("input_dir", type=Path, help="입력 폴더")
    p_merge.add_argument("output", type=Path, nargs="?", help="출력 HWPX")
    p_merge.add_argument("--sort", choices=["name", "modified"], default="name")
    p_merge.add_argument("--style", default="formal")
    p_merge.add_argument("--config", type=Path, default=None)

    # ui (Streamlit)
    sub.add_parser("ui", help="Streamlit 웹 UI 실행 (브라우저)")

    # gui (Native)
    sub.add_parser("gui", help="네이티브 Windows GUI 실행 (창)")

    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

    if args.command is None:
        parser.print_help()
        sys.exit(0)

    loader = ConfigLoader()

    if args.command == "ui":
        _launch_ui()
        return

    if args.command == "gui":
        _launch_gui()
        return

    # 설정 로드
    if hasattr(args, "config") and args.config:
        config = loader.load_user_config(args.config)
    else:
        config = loader.build_config(
            style_preset=getattr(args, "style", "formal"),
            numbering_preset=getattr(args, "numbering", "official"),
            report_template=getattr(args, "template", None),
        )

    if args.command == "convert":
        from md2hwp.converter.batch import convert_single
        result = convert_single(args.input, args.output, config)
        print(f"[SUCCESS] 변환 완료: {result}")

    elif args.command == "batch":
        from md2hwp.converter.batch import convert_batch
        results = convert_batch(args.input_dir, args.output_dir, config)
        print(f"[SUCCESS] 일괄 변환 완료: {len(results)}개 파일")

    elif args.command == "merge":
        from md2hwp.converter.batch import convert_merge
        result = convert_merge(
            args.input_dir, args.output, config, sort_key=args.sort
        )
        print(f"[SUCCESS] 병합 변환 완료: {result}")


def _launch_ui() -> None:
    """Streamlit UI 실행."""
    import subprocess
    app_path = Path(__file__).parent / "app.py"
    subprocess.run(
        [sys.executable, "-m", "streamlit", "run", str(app_path)],
        check=True,
    )


def _launch_gui() -> None:
    """네이티브 PyQt6 GUI 실행."""
    from md2hwp.ui.native_app import run_app
    run_app()


if __name__ == "__main__":
    main()
