#!/usr/bin/env python3
"""Safely invoke OCRmyPDF as an optional preprocessing step for a PDF copy."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import uuid
from pathlib import Path


class ToolError(RuntimeError):
    """A user-facing, non-traceback error."""


def different_paths(input_path: Path, output_path: Path) -> bool:
    """Compare normalized absolute paths without requiring either file to exist."""
    return os.path.normcase(os.path.abspath(input_path)) != os.path.normcase(os.path.abspath(output_path))


def build_command(args: argparse.Namespace, destination: Path) -> list[str]:
    command = [args.command, "--language", args.language]
    if args.deskew:
        command.append("--deskew")
    if args.rotate_pages:
        command.append("--rotate-pages")
    if args.force:
        command.append("--force-ocr")
    if args.skip_text:
        command.append("--skip-text")
    command.extend((str(args.input), str(destination)))
    return command


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run OCRmyPDF without modifying the input PDF.")
    parser.add_argument("input", type=Path, help="Existing input PDF.")
    parser.add_argument("output", type=Path, help="New output PDF path; it must differ from input.")
    parser.add_argument("--language", default="chi_sim+eng", help="OCRmyPDF language string (default: chi_sim+eng).")
    parser.add_argument("--deskew", action="store_true", help="Ask OCRmyPDF to deskew pages.")
    parser.add_argument("--rotate-pages", action="store_true", help="Ask OCRmyPDF to rotate pages when detected.")
    text_mode = parser.add_mutually_exclusive_group()
    text_mode.add_argument("--force", action="store_true", help="Pass --force-ocr to OCRmyPDF.")
    text_mode.add_argument("--skip-text", action="store_true", help="Pass --skip-text to OCRmyPDF.")
    parser.add_argument("--overwrite", action="store_true", help="Allow atomically replacing an existing output after success.")
    parser.add_argument("--command", default="ocrmypdf", help="OCRmyPDF executable (default: ocrmypdf on PATH).")
    parser.add_argument("--dry-run", action="store_true", help="Print the command as JSON without invoking OCRmyPDF.")
    return parser


def run(args: argparse.Namespace) -> int:
    if not args.input.is_file():
        raise ToolError(f"Input PDF does not exist or is not a file: {args.input}")
    if not different_paths(args.input, args.output):
        raise ToolError("Input and output must be different paths; source PDFs are never modified.")
    if args.output.exists() and not args.overwrite:
        raise ToolError(f"Output already exists: {args.output}. Pass --overwrite to replace it after a successful run.")
    if not args.dry_run and shutil.which(args.command) is None and not Path(args.command).is_file():
        raise ToolError(f"OCRmyPDF executable was not found: {args.command}")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    destination = args.output
    if args.output.exists() and args.overwrite:
        destination = args.output.with_name(f".{args.output.stem}.ocrmypdf-{uuid.uuid4().hex}.pdf")
    command = build_command(args, destination)
    if args.dry_run:
        print(json.dumps({"command": command, "destination": str(destination)}, ensure_ascii=False))
        return 0
    try:
        subprocess.run(command, check=True)
    except subprocess.CalledProcessError as exc:
        raise ToolError(f"OCRmyPDF exited with code {exc.returncode}.") from exc
    except OSError as exc:
        raise ToolError(f"Could not start OCRmyPDF: {exc}") from exc
    if destination != args.output:
        # os.replace is atomic on one filesystem and only occurs after OCRmyPDF succeeds.
        os.replace(destination, args.output)
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return run(args)
    except ToolError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
