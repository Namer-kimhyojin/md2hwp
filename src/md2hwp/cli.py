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
import os
import subprocess
import sys
import time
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
    project_root = Path(__file__).resolve().parents[2]
    scripts_dir = project_root / ".venv" / "Scripts"
    venv_python = scripts_dir / "python.exe"
    venv_pythonw = scripts_dir / "pythonw.exe"
    log_dir = project_root / ".md2hwp_tmp"
    stdout_path = log_dir / "ui-stdout.log"
    stderr_path = log_dir / "ui-stderr.log"

    if os.name == "nt":
        python_exec = str(venv_pythonw if venv_pythonw.exists() else venv_python if venv_python.exists() else sys.executable)
        env = os.environ.copy()
        env.setdefault("STREAMLIT_BROWSER_GATHER_USAGE_STATS", "false")
        log_dir.mkdir(parents=True, exist_ok=True)

        creationflags = 0
        if Path(python_exec).name.lower() == "python.exe":
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

        with stdout_path.open("ab") as stdout_handle, stderr_path.open("ab") as stderr_handle:
            proc = subprocess.Popen(
                [python_exec, "-m", "streamlit", "run", str(app_path)],
                cwd=project_root,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=stdout_handle,
                stderr=stderr_handle,
                creationflags=creationflags,
            )

        time.sleep(1.0)
        if proc.poll() is not None:
            print(
                "[ERROR] UI process exited unexpectedly. "
                "Close existing Streamlit processes and try again."
            )
            print(f"[INFO] Python used: {python_exec}")
            print(f"[INFO] Logs: {stderr_path}")
            sys.exit(proc.returncode or 1)

        print("[INFO] UI started: http://127.0.0.1:8501")
        print(f"[INFO] Logs: {stdout_path}")
        return

    python_exec = str(venv_python) if venv_python.exists() else sys.executable
    result = subprocess.run(
        [python_exec, "-m", "streamlit", "run", str(app_path)],
        check=False,
    )
    if result.returncode != 0:
        print(
            "[ERROR] UI process exited unexpectedly. "
            "Close existing Streamlit processes and try again."
        )
        print(f"[INFO] Python used: {python_exec}")
        sys.exit(result.returncode)


if __name__ == "__main__":
    main()
