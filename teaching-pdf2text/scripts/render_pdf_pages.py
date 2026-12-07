#!/usr/bin/env python3
"""Render selected PDF pages to PNGs for direct visual transcription and review."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path
from typing import Any


class ToolError(RuntimeError):
    """A user-facing, non-traceback error."""


def load_fitz() -> Any | None:
    try:
        import fitz  # PyMuPDF
    except ImportError:
        return None
    return fitz


def png_size(path: Path) -> tuple[int, int]:
    with path.open("rb") as stream:
        header = stream.read(24)
    if len(header) != 24 or header[:8] != b"\x89PNG\r\n\x1a\n":
        raise ToolError(f"Poppler did not create a valid PNG: {path}")
    return struct.unpack(">II", header[16:24])


def find_poppler_executable(name: str) -> str | None:
    command = shutil.which(name)
    if command is None:
        return None
    path = Path(command)
    if path.suffix.lower() == ".cmd":
        for parent in path.parents:
            candidates = (
                parent / "Library" / "bin" / f"{name}.exe",
                parent / "native" / "poppler" / "Library" / "bin" / f"{name}.exe",
            )
            for candidate in candidates:
                if candidate.is_file():
                    return str(candidate)
    return command


def poppler_page_count(input_path: Path) -> int:
    command = find_poppler_executable("pdfinfo")
    if command is None:
        raise ToolError("Neither PyMuPDF nor Poppler pdfinfo/pdftoppm is available.")
    completed = subprocess.run(
        [command, str(input_path)], capture_output=True, text=True, errors="replace", check=False
    )
    match = re.search(r"(?m)^Pages:\s*(\d+)\s*$", completed.stdout)
    if completed.returncode != 0 or match is None:
        raise ToolError(f"pdfinfo could not read page count for '{input_path}'.")
    return int(match.group(1))


def render_with_poppler(input_path: Path, target: Path, page_number: int, dpi: int) -> tuple[int, int]:
    command = find_poppler_executable("pdftoppm")
    if command is None:
        raise ToolError("PyMuPDF is unavailable and Poppler pdftoppm was not found.")
    prefix = target.with_suffix("")
    completed = subprocess.run(
        [command, "-f", str(page_number), "-l", str(page_number), "-singlefile", "-png", "-r", str(dpi), str(input_path), str(prefix)],
        capture_output=True,
        text=True,
        errors="replace",
        check=False,
    )
    if completed.returncode != 0 or not target.is_file():
        raise ToolError(f"pdftoppm failed while rendering page {page_number}: {completed.stderr.strip()}")
    return png_size(target)


def parse_page_range(specification: str | None, page_count: int) -> list[int]:
    """Parse 1-based comma-separated page ranges such as ``1,3-5``."""
    if page_count < 1:
        return []
    if specification is None or not specification.strip():
        return list(range(1, page_count + 1))
    selected: set[int] = set()
    for item in specification.split(","):
        item = item.strip()
        pieces = item.split("-", maxsplit=1)
        if not item or len(pieces) > 2 or not all(piece.strip().isdigit() for piece in pieces):
            raise ToolError(f"Invalid --pages item '{item}'. Use 1-based values such as '1,3-5'.")
        start = int(pieces[0])
        end = int(pieces[-1])
        if start < 1 or end < start or end > page_count:
            raise ToolError(f"Page range '{item}' is outside the available 1-{page_count} pages.")
        selected.update(range(start, end + 1))
    return sorted(selected)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Render selected PDF pages as PNG images plus a UTF-8 manifest.")
    parser.add_argument("input", type=Path, help="Input PDF path.")
    parser.add_argument("output_dir", type=Path, help="Directory for page PNGs and manifest JSON.")
    parser.add_argument("--pages", help="1-based pages, for example 1,3-5 (default: all pages).")
    parser.add_argument("--dpi", type=int, default=300, help="PNG resolution (default: 300).")
    parser.add_argument(
        "--annots", choices=("include", "exclude"), default="include",
        help="Render PDF annotations or omit them (default: include).",
    )
    parser.add_argument("--prefix", default="page", help="PNG filename prefix (default: page).")
    parser.add_argument("--overwrite", action="store_true", help="Allow replacing existing target PNGs and manifest.")
    return parser


def render(args: argparse.Namespace) -> dict[str, Any]:
    if args.dpi <= 0:
        raise ToolError("--dpi must be greater than zero.")
    if not args.prefix or any(character in args.prefix for character in "\\/:"):
        raise ToolError("--prefix must be a non-empty filename prefix without path separators or ':'.")
    if not args.input.is_file():
        raise ToolError(f"Input PDF does not exist or is not a file: {args.input}")

    fitz = load_fitz()
    document = None
    if fitz is not None:
        try:
            document = fitz.open(args.input)
        except Exception as exc:
            raise ToolError(f"Cannot open PDF '{args.input}': {exc}") from exc
    try:
        page_count = document.page_count if document is not None else poppler_page_count(args.input)
        selected_pages = parse_page_range(args.pages, page_count)
        targets = [args.output_dir / f"{args.prefix}-{page_number:04d}.png" for page_number in selected_pages]
        manifest_path = args.output_dir / "manifest.json"
        collisions = [path for path in [*targets, manifest_path] if path.exists()]
        if collisions and not args.overwrite:
            names = ", ".join(str(path) for path in collisions[:3])
            suffix = " ..." if len(collisions) > 3 else ""
            raise ToolError(f"Refusing to overwrite existing output(s): {names}{suffix}. Pass --overwrite explicitly.")
        args.output_dir.mkdir(parents=True, exist_ok=True)
        scale = args.dpi / 72.0
        entries: list[dict[str, Any]] = []
        for page_number, target in zip(selected_pages, targets):
            if document is not None:
                page = document[page_number - 1]
                pixmap = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False, annots=args.annots == "include")
                pixmap.save(target)
                width, height = pixmap.width, pixmap.height
                renderer = "pymupdf"
            else:
                if args.annots == "exclude":
                    raise ToolError("--annots exclude requires PyMuPDF; Poppler fallback renders annotations.")
                width, height = render_with_poppler(args.input, target, page_number, args.dpi)
                renderer = "poppler"
            entries.append(
                {
                    "page": page_number,
                    "file": target.name,
                    "dpi": args.dpi,
                    "width_pixels": width,
                    "height_pixels": height,
                    "annotations": args.annots,
                    "renderer": renderer,
                }
            )
    finally:
        if document is not None:
            document.close()
    manifest = {
        "schema_version": "1.0",
        "input": str(args.input),
        "output_dir": str(args.output_dir),
        "page_count": len(entries),
        "pages": entries,
    }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        render(args)
    except ToolError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
