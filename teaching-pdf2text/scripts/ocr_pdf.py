#!/usr/bin/env python3
"""Extract native PDF text or page-level OCR into a reviewable UTF-8 JSON file."""

from __future__ import annotations

import argparse
import io
import json
import re
import sys
from pathlib import Path
from typing import Any, Iterable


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


def parse_page_range(specification: str | None, page_count: int) -> list[int]:
    """Parse a 1-based comma-separated page range, rejecting invalid selections."""
    if page_count < 1:
        return []
    if specification is None or not specification.strip():
        return list(range(1, page_count + 1))

    selected: set[int] = set()
    for part in specification.split(","):
        part = part.strip()
        if not part:
            raise ToolError("--pages contains an empty item; use values such as '1,3-5'.")
        match = re.fullmatch(r"(\d+)(?:\s*-\s*(\d+))?", part)
        if match is None:
            raise ToolError(f"Invalid --pages item '{part}'. Use 1-based values such as '1,3-5'.")
        start = int(match.group(1))
        end = int(match.group(2) or start)
        if start < 1 or end < start or end > page_count:
            raise ToolError(f"Page range '{part}' is outside the available 1-{page_count} pages.")
        selected.update(range(start, end + 1))
    return sorted(selected)


def native_character_count(text: str) -> int:
    return len("".join(text.split()))


def bbox_to_list(values: Iterable[float]) -> list[float]:
    return [round(float(value), 3) for value in values]


def native_page(page: Any, page_number: int, dpi: int, language: str) -> dict[str, Any]:
    text = page.get_text("text")
    blocks: list[dict[str, Any]] = []
    for block in page.get_text("blocks"):
        x0, y0, x1, y1, block_text, block_number, block_type = block[:7]
        if block_type == 0 and block_text.strip():
            blocks.append(
                {
                    "text": block_text,
                    "bbox": bbox_to_list((x0, y0, x1, y1)),
                    "block_number": int(block_number),
                }
            )
    return {
        "page": page_number,
        "source": "native",
        "dpi": dpi,
        "language": language,
        "text": text,
        "blocks": blocks,
        "warnings": [],
    }


def render_page(page: Any, dpi: int) -> Any:
    fitz = load_fitz()
    scale = dpi / 72.0
    return page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)


def scale_pixel_bbox(bbox: Iterable[float], dpi: int) -> list[float]:
    """Convert rendered-image pixels to PDF points."""
    return [round(float(value) * 72.0 / dpi, 3) for value in bbox]


def tesseract_page(
    pixmap: Any,
    page_number: int,
    dpi: int,
    language: str,
    tesseract_cmd: str | None,
    tessdata_dir: Path | None,
    psm: int,
    timeout: float | None,
) -> dict[str, Any]:
    try:
        import pytesseract
        from PIL import Image
    except ImportError as exc:
        raise ToolError(
            "Tesseract mode requires both 'pytesseract' and 'Pillow' in the selected "
            "isolated environment. The Tesseract executable and requested language data "
            "must also be installed."
        ) from exc
    if tesseract_cmd:
        pytesseract.pytesseract.tesseract_cmd = tesseract_cmd
    config = f"--psm {psm}"
    if tessdata_dir:
        config += f' --tessdata-dir "{tessdata_dir}"'
    image = Image.open(io.BytesIO(pixmap.tobytes("png")))
    try:
        data = pytesseract.image_to_data(
            image,
            lang=language,
            config=config,
            output_type=pytesseract.Output.DICT,
            timeout=timeout,
        )
    except RuntimeError as exc:
        raise ToolError(f"Tesseract failed on page {page_number}: {exc}") from exc
    except pytesseract.TesseractNotFoundError as exc:
        raise ToolError(f"Tesseract executable was not found: {exc}") from exc

    blocks: list[dict[str, Any]] = []
    words: list[str] = []
    for index, raw_text in enumerate(data["text"]):
        text = str(raw_text).strip()
        if not text:
            continue
        try:
            confidence = float(data["conf"][index])
        except (TypeError, ValueError):
            confidence = None
        block: dict[str, Any] = {
            "text": text,
            "bbox": scale_pixel_bbox(
                (
                    data["left"][index],
                    data["top"][index],
                    data["left"][index] + data["width"][index],
                    data["top"][index] + data["height"][index],
                ),
                dpi,
            ),
        }
        if confidence is not None:
            block["confidence"] = confidence
        blocks.append(block)
        words.append(text)
    return {
        "page": page_number,
        "source": "tesseract",
        "dpi": dpi,
        "language": language,
        "text": " ".join(words),
        "blocks": blocks,
        "warnings": ["OCR text and geometry require human review; mathematical formulas are not OMML."],
    }


def as_builtin(value: Any) -> Any:
    """Convert common Paddle result containers to plain Python data."""
    if hasattr(value, "to_dict"):
        try:
            return as_builtin(value.to_dict())
        except Exception:
            pass
    if hasattr(value, "res"):
        return as_builtin(value.res)
    if isinstance(value, dict):
        return {str(key): as_builtin(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [as_builtin(item) for item in value]
    if hasattr(value, "tolist"):
        return value.tolist()
    return value


def paddle_blocks(result: Any, dpi: int) -> tuple[list[dict[str, Any]], list[str]]:
    """Extract recognized text and boxes from common PaddleOCR 3.x result layouts."""
    payload = as_builtin(result)
    if isinstance(payload, list) and len(payload) == 1:
        payload = payload[0]
    if not isinstance(payload, dict):
        return [], ["PaddleOCR returned an unrecognized result structure; inspect raw backend output."]
    texts = payload.get("rec_texts") or payload.get("texts") or []
    boxes = payload.get("rec_boxes") or payload.get("dt_polys") or payload.get("boxes") or []
    scores = payload.get("rec_scores") or payload.get("scores") or []
    if not isinstance(texts, list):
        texts = list(texts)
    if not isinstance(boxes, list):
        boxes = list(boxes)
    blocks: list[dict[str, Any]] = []
    for index, raw_text in enumerate(texts):
        text = str(raw_text).strip()
        if not text:
            continue
        block: dict[str, Any] = {"text": text}
        if index < len(boxes):
            points = boxes[index]
            try:
                if len(points) == 4 and not isinstance(points[0], (list, tuple)):
                    pixel_bbox = points
                else:
                    flat = [float(coordinate) for point in points for coordinate in point]
                    pixel_bbox = (min(flat[0::2]), min(flat[1::2]), max(flat[0::2]), max(flat[1::2]))
                block["bbox"] = scale_pixel_bbox(pixel_bbox, dpi)
            except (TypeError, ValueError, IndexError):
                pass
        if index < len(scores):
            try:
                block["confidence"] = float(scores[index])
            except (TypeError, ValueError):
                pass
        blocks.append(block)
    warnings: list[str] = []
    if not blocks:
        warnings.append("PaddleOCR returned no parseable text blocks; inspect backend compatibility and image quality.")
    return blocks, warnings


def paddle_page(pixmap: Any, page_number: int, dpi: int, language: str) -> dict[str, Any]:
    try:
        import numpy as np
        from paddleocr import PaddleOCR
    except ImportError as exc:
        raise ToolError(
            "Paddle mode requires 'paddleocr' 3.x and its runtime dependencies in the "
            "selected isolated environment."
        ) from exc
    pixels = np.frombuffer(pixmap.samples, dtype=np.uint8).reshape(pixmap.height, pixmap.width, pixmap.n)
    if pixmap.n > 3:
        pixels = pixels[:, :, :3]
    try:
        engine = PaddleOCR(lang=language)
        prediction = engine.predict(pixels)
        result = next(iter(prediction), None)
    except Exception as exc:
        raise ToolError(f"PaddleOCR failed on page {page_number}: {exc}") from exc
    blocks, warnings = paddle_blocks(result, dpi)
    return {
        "page": page_number,
        "source": "paddle",
        "dpi": dpi,
        "language": language,
        "text": "\n".join(block["text"] for block in blocks),
        "blocks": blocks,
        "warnings": warnings + ["OCR text and geometry require human review; mathematical formulas are not OMML."],
    }


def extract_pdf(args: argparse.Namespace) -> dict[str, Any]:
    if args.dpi <= 0:
        raise ToolError("--dpi must be greater than zero.")
    if args.native_min_chars < 0:
        raise ToolError("--native-min-chars must be zero or greater.")
    if not args.input.is_file():
        raise ToolError(f"Input PDF does not exist or is not a file: {args.input}")
    if args.backend == "auto" and args.ocr_backend is None:
        raise ToolError("--backend auto requires explicit --ocr-backend tesseract or paddle.")

    fitz = load_fitz()
    try:
        document = fitz.open(args.input)
    except Exception as exc:
        raise ToolError(f"Cannot open PDF '{args.input}': {exc}") from exc
    pages: list[dict[str, Any]] = []
    top_warnings: list[str] = []
    try:
        selected_pages = parse_page_range(args.pages, document.page_count)
        for page_number in selected_pages:
            page = document[page_number - 1]
            native = native_page(page, page_number, args.dpi, args.language)
            use_ocr = args.backend in {"tesseract", "paddle"} or (
                args.backend == "auto" and native_character_count(native["text"]) < args.native_min_chars
            )
            if not use_ocr:
                pages.append(native)
                continue
            chosen_backend = args.backend if args.backend in {"tesseract", "paddle"} else args.ocr_backend
            pixmap = render_page(page, args.dpi)
            if chosen_backend == "tesseract":
                ocr = tesseract_page(
                    pixmap, page_number, args.dpi, args.language, args.tesseract_cmd,
                    args.tessdata_dir, args.psm, args.timeout,
                )
            else:
                ocr = paddle_page(pixmap, page_number, args.dpi, args.paddle_language)
            if args.backend == "auto":
                ocr["warnings"].insert(0, "Auto mode fell back from sparse native text to OCR.")
            pages.append(ocr)
    finally:
        document.close()
    return {
        "schema_version": "1.0",
        "input": str(args.input),
        "backend": args.backend,
        "ocr_backend": args.ocr_backend,
        "dpi": args.dpi,
        "language": args.language,
        "pages": pages,
        "warnings": top_warnings,
    }


def write_outputs(payload: dict[str, Any], output: Path | None, text_output: Path | None) -> None:
    collisions = [path for path in (output, text_output) if path is not None and path.exists()]
    if collisions:
        joined = ", ".join(str(path) for path in collisions)
        raise ToolError(f"Refusing to overwrite existing output(s): {joined}")
    content = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    if output is None:
        sys.stdout.write(content)
    else:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(content, encoding="utf-8")
    if text_output is not None:
        text_output.parent.mkdir(parents=True, exist_ok=True)
        separator = "\n\n"
        text_output.write_text(separator.join(page["text"] for page in payload["pages"]) + "\n", encoding="utf-8")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Extract native text or OCR selected PDF pages to reviewable UTF-8 JSON.")
    parser.add_argument("input", type=Path, help="Input PDF path.")
    parser.add_argument("-o", "--output", type=Path, help="Write JSON here (default: stdout).")
    parser.add_argument("--text-output", type=Path, help="Optionally write concatenated page text as UTF-8.")
    parser.add_argument("--backend", choices=("native", "auto", "tesseract", "paddle"), default="auto")
    parser.add_argument("--ocr-backend", choices=("tesseract", "paddle"), help="Required with --backend auto.")
    parser.add_argument("--pages", help="1-based pages, for example 1,3-5 (default: all pages).")
    parser.add_argument("--dpi", type=int, default=300, help="Render resolution for OCR (default: 300).")
    parser.add_argument("--language", default="chi_sim+eng", help="Backend language string (default: chi_sim+eng).")
    parser.add_argument("--paddle-language", default="ch", help="PaddleOCR language/model code (default: ch).")
    parser.add_argument("--native-min-chars", type=int, default=20, help="Auto-mode OCR threshold (default: 20).")
    parser.add_argument("--tesseract-cmd", help="Path to the Tesseract executable.")
    parser.add_argument("--tessdata-dir", type=Path, help="Directory containing Tesseract language data.")
    parser.add_argument("--psm", type=int, default=6, help="Tesseract page segmentation mode (default: 6).")
    parser.add_argument("--timeout", type=float, help="Per-page Tesseract timeout in seconds.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        write_outputs(extract_pdf(args), args.output, args.text_output)
    except ToolError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
