#!/usr/bin/env python3
"""Inspect PDF pages before choosing a text-extraction or OCR workflow."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


class ToolError(RuntimeError):
    """A user-facing, non-traceback error."""


def load_fitz() -> Any:
    try:
        import fitz  # PyMuPDF
    except ImportError as exc:
        raise ToolError(
            "PyMuPDF is required. Install it in the selected isolated environment "
            "(for example, package 'PyMuPDF') before running this script."
        ) from exc
    return fitz


def native_character_count(text: str) -> int:
    """Count meaningful native-text characters, ignoring whitespace."""
    return len("".join(text.split()))


def inspect_pdf(input_path: Path, min_native_chars: int) -> dict[str, Any]:
    """Return page-level native-text and image diagnostics."""
    fitz = load_fitz()
    if not input_path.is_file():
        raise ToolError(f"Input PDF does not exist or is not a file: {input_path}")
    if min_native_chars < 0:
        raise ToolError("--min-native-chars must be zero or greater.")

    try:
        document = fitz.open(input_path)
    except Exception as exc:  # PyMuPDF exposes several version-specific errors.
        raise ToolError(f"Cannot open PDF '{input_path}': {exc}") from exc

    pages: list[dict[str, Any]] = []
    try:
        for index, page in enumerate(document, start=1):
            native_text = page.get_text("text")
            native_chars = native_character_count(native_text)
            image_count = len(page.get_images(full=True))
            recommended_ocr = native_chars < min_native_chars
            pages.append(
                {
                    "page": index,
                    "native_characters": native_chars,
                    "image_count": image_count,
                    "recommended_ocr": recommended_ocr,
                    "recommendation": "ocr" if recommended_ocr else "native",
                }
            )
    finally:
        document.close()

    return {
        "schema_version": "1.0",
        "input": str(input_path),
        "page_count": len(pages),
        "min_native_characters": min_native_chars,
        "pages": pages,
    }


def write_json(payload: dict[str, Any], output: Path | None) -> None:
    content = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    if output is None:
        sys.stdout.write(content)
        return
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(content, encoding="utf-8")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Report per-page native-text coverage and embedded-image counts."
    )
    parser.add_argument("input", type=Path, help="Input PDF path.")
    parser.add_argument(
        "-o", "--output", type=Path, help="Write UTF-8 JSON to this path (default: stdout)."
    )
    parser.add_argument(
        "--min-native-chars",
        type=int,
        default=20,
        help="Recommend OCR below this whitespace-normalized character count (default: 20).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        write_json(inspect_pdf(args.input, args.min_native_chars), args.output)
    except ToolError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
