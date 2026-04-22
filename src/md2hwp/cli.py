"""CLI entrypoint for md2hwp.

Usage:
    md2hwp convert input.md output.hwpx
    md2hwp batch ./input_dir ./output_dir
    md2hwp merge ./input_dir merged.hwpx
    md2hwp ui
"""

from __future__ import annotations

import argparse
import logging
import subprocess
import sys
from pathlib import Path

from md2hwp.config.loader import ConfigLoader


def main() -> None:
    """CLI main function."""
    parser = argparse.ArgumentParser(
        prog="md2hwp",
        description="Convert AI-generated markdown to HWPX reports.",
    )
    sub = parser.add_subparsers(dest="command", help="Command")

    # convert
    p_convert = sub.add_parser("convert", help="Convert one MD file to HWPX")
    p_convert.add_argument("input", type=Path, help="Input markdown file")
    p_convert.add_argument("output", type=Path, nargs="?", help="Output HWPX file")
    p_convert.add_argument("--style", default="formal", help="Style preset")
    p_convert.add_argument("--numbering", default="official", help="Numbering preset")
    p_convert.add_argument("--template", default=None, help="Report template")
    p_convert.add_argument("--config", type=Path, default=None, help="User config JSON path")

    # batch
    p_batch = sub.add_parser("batch", help="Convert all MD files in a folder")
    p_batch.add_argument("input_dir", type=Path, help="Input folder")
    p_batch.add_argument("output_dir", type=Path, nargs="?", help="Output folder")
    p_batch.add_argument("--style", default="formal")
    p_batch.add_argument("--config", type=Path, default=None)

    # merge
    p_merge = sub.add_parser("merge", help="Merge all MD files in a folder into one HWPX")
    p_merge.add_argument("input_dir", type=Path, help="Input folder")
    p_merge.add_argument("output", type=Path, nargs="?", help="Output HWPX")
    p_merge.add_argument("--sort", choices=["name", "modified"], default="name")
    p_merge.add_argument("--style", default="formal")
    p_merge.add_argument("--config", type=Path, default=None)

    # ui
    sub.add_parser("ui", help="Run Streamlit web UI")

    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

    if args.command is None:
        parser.print_help()
        sys.exit(0)

    if args.command == "ui":
        _launch_ui()
        return

    loader = ConfigLoader()

    # load config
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
        print(f"[SUCCESS] Conversion complete: {result}")

    elif args.command == "batch":
        from md2hwp.converter.batch import convert_batch

        results = convert_batch(args.input_dir, args.output_dir, config)
        print(f"[SUCCESS] Batch conversion complete: {len(results)} files")

    elif args.command == "merge":
        from md2hwp.converter.batch import convert_merge

        result = convert_merge(
            args.input_dir, args.output, config, sort_key=args.sort
        )
        print(f"[SUCCESS] Merge conversion complete: {result}")


def _launch_ui() -> None:
    """Run Streamlit web UI."""
    app_path = Path(__file__).parent / "app.py"
    subprocess.run(
        [sys.executable, "-m", "streamlit", "run", str(app_path)],
        check=True,
    )


if __name__ == "__main__":
    main()
