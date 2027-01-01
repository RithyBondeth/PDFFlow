"""Page numbering: stamp page numbers into the header or footer of a PDF.

Uses Base-14 Helvetica so no font is embedded and output size stays small.
Rotated pages are stamped through a visible-space overlay sheet (mirroring
watermark_ops.py) so numbers always land upright in the chosen visual corner
or centre regardless of each page's ``/Rotate`` attribute.
"""

from __future__ import annotations

import fitz  # PyMuPDF

from app.core.errors import ValidationError
from app.worker.operations import OperationContext, OperationResult, register
from app.worker.operations.batch import run_batch
from app.worker.operations.pageranges import parse as parse_pages
from app.worker.operations.pdf_ops import _stem

FONT = "helv"
POSITIONS = (
    "bottom_center",
    "bottom_right",
    "bottom_left",
    "top_center",
    "top_right",
    "top_left",
)
FORMATS = ("number", "page_of_total", "page_word_of_total")
FONT_SIZES = (9, 11, 14)
MAX_START_AT = 99_999
# Subtle dark slate so numbers stay legible without overpowering page text.
TEXT_COLOR = (0.2, 0.2, 0.2)
MARGIN_X = 36.0
MARGIN_Y = 24.0


def _choice(options: dict, key: str, allowed, default):
    value = options.get(key, default)
    if value not in allowed:
        raise ValidationError(f"Unsupported page numbering {key}.")
    return value


def _start_at(options: dict) -> int:
    value = options.get("startAt", 1)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError("Starting page number must be a whole number.")
    if not 1 <= value <= MAX_START_AT:
        raise ValidationError(
            f"Starting page number must be between 1 and {MAX_START_AT}."
        )
    return value


def _format_label(fmt: str, number: int, total: int) -> str:
    if fmt == "page_of_total":
        return f"{number} / {total}"
    if fmt == "page_word_of_total":
        return f"Page {number} of {total}"
    return str(number)


def _number_sheet(
    page_w: float,
    page_h: float,
    label: str,
    position: str,
    font_size: int,
) -> fitz.Document:
    font = fitz.Font(FONT)
    text_w = font.text_length(label, fontsize=font_size)
    margin_x = min(MARGIN_X, page_w * 0.12)
    margin_y = min(MARGIN_Y, page_h * 0.12)

    vertical, horizontal = position.split("_", maxsplit=1)
    if horizontal == "left":
        x = margin_x
    elif horizontal == "right":
        x = max(margin_x, page_w - margin_x - text_w)
    else:
        x = max(0.0, (page_w - text_w) / 2)

    if vertical == "top":
        y = margin_y + font_size * font.ascender
    else:
        y = max(font_size * font.ascender, page_h - margin_y)

    sheet = fitz.open()
    page = sheet.new_page(width=page_w, height=page_h)
    page.insert_text(
        fitz.Point(x, y),
        label,
        fontname=FONT,
        fontsize=font_size,
        color=TEXT_COLOR,
    )
    return sheet


def _page_numbers_one(ctx: OperationContext) -> OperationResult:
    position = _choice(ctx.options, "position", POSITIONS, "bottom_center")
    fmt = _choice(ctx.options, "format", FORMATS, "number")
    font_size = _choice(ctx.options, "fontSize", FONT_SIZES, 11)
    start_at = _start_at(ctx.options)

    try:
        document = fitz.open(ctx.inputs[0])
    except (fitz.FileDataError, RuntimeError) as exc:
        raise ValidationError("This file is not a readable PDF.") from exc

    output = ctx.workdir / "numbered.pdf"
    with document:
        if document.is_encrypted:
            raise ValidationError("This PDF is password protected. Unlock it first.")
        if document.page_count == 0:
            raise ValidationError("This PDF has no pages.")

        targets = parse_pages(ctx.options.get("pages"), document.page_count)
        total = start_at + len(targets) - 1

        for offset, index in enumerate(targets):
            page = document[index]
            rotation = page.rotation
            visible = page.rect
            label = _format_label(fmt, start_at + offset, total)
            sheet = _number_sheet(
                visible.width, visible.height, label, position, font_size
            )
            try:
                page.set_rotation(0)
                page.show_pdf_page(
                    page.rect, sheet, 0, overlay=True, rotate=rotation
                )
                page.set_rotation(rotation)
            finally:
                sheet.close()
            ctx.progress(30 + int(60 * (offset + 1) / len(targets)), "stamping")

        document.save(output, garbage=3, deflate=True)

    return OperationResult(
        output,
        f"{_stem(ctx.original_names[0])}-numbered.pdf",
        {
            "numberedPages": len(targets),
            "startAt": start_at,
            "position": position,
            "format": fmt,
        },
    )


@register("page_numbers")
def page_numbers(ctx: OperationContext) -> OperationResult:
    return run_batch(ctx, _page_numbers_one, zip_stem="numbered-pdfs", stage="stamping")
