"""Visual PDF signing: stamp a drawn, typed or uploaded PNG signature onto a page.

Coordinates arrive as fractions of the visible page (0..1) so the browser
preview and server placement agree regardless of page dimensions or ``/Rotate``.
"""

from __future__ import annotations

import base64
import binascii
import io
import math

import fitz  # PyMuPDF
from PIL import Image

from app.core.errors import ValidationError
from app.worker.operations import OperationContext, OperationResult, register
from app.worker.operations.pdf_ops import _stem

_DATA_URL_PREFIX = "data:image/png;base64,"
MAX_SIGNATURE_BYTES = 512 * 1024  # 512 KB decoded PNG cap
MAX_SIGNATURE_SIDE = 2000
MIN_WIDTH_FRAC = 0.05
MAX_WIDTH_FRAC = 0.85


def _fraction(options: dict, key: str, default: float, low: float, high: float) -> float:
    value = options.get(key, default)
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValidationError(f"Invalid signature {key}.")
    number = float(value)
    if not math.isfinite(number) or not low <= number <= high:
        raise ValidationError(f"Invalid signature {key}.")
    return number


def _page_number(options: dict, page_count: int) -> int:
    value = options.get("page", 1)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError("Choose a valid page number to sign.")
    if not 1 <= value <= page_count:
        raise ValidationError(
            f"Page {value} is out of range — this document has {page_count} pages."
        )
    return value


def _decode_signature(options: dict) -> tuple[bytes, float]:
    """Decode and validate a base64 PNG data URL, returning ``(png_bytes, aspect)``."""
    raw_url = options.get("signatureDataUrl")
    if not isinstance(raw_url, str) or not raw_url.startswith(_DATA_URL_PREFIX):
        raise ValidationError("Draw, type or upload a signature first.")

    encoded = raw_url[len(_DATA_URL_PREFIX) :]
    # Fast upper-bound check before allocating decoded bytes.
    if not encoded or len(encoded) > int(MAX_SIGNATURE_BYTES * 1.4):
        raise ValidationError("Signature image is too large.")

    try:
        decoded = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValidationError("Signature image data is invalid.") from exc

    if not decoded or len(decoded) > MAX_SIGNATURE_BYTES:
        raise ValidationError("Signature image is too large.")

    try:
        with Image.open(io.BytesIO(decoded)) as image:
            if image.format != "PNG":
                raise ValidationError("Signature must be a PNG image.")
            if image.width <= 0 or image.height <= 0:
                raise ValidationError("Signature image is empty.")
            if image.width > MAX_SIGNATURE_SIDE or image.height > MAX_SIGNATURE_SIDE:
                raise ValidationError("Signature image dimensions are too large.")
            rgba = image.convert("RGBA")
    except ValidationError:
        raise
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise ValidationError("Signature image could not be read.") from exc

    buf = io.BytesIO()
    rgba.save(buf, format="PNG", optimize=True)
    return buf.getvalue(), rgba.height / rgba.width


@register("sign")
def sign(ctx: OperationContext) -> OperationResult:
    png_bytes, aspect = _decode_signature(ctx.options)
    x_frac = _fraction(ctx.options, "x", 0.62, 0.0, 1.0)
    y_frac = _fraction(ctx.options, "y", 0.80, 0.0, 1.0)
    width_frac = _fraction(
        ctx.options, "width", 0.26, MIN_WIDTH_FRAC, MAX_WIDTH_FRAC
    )

    try:
        document = fitz.open(ctx.inputs[0])
    except (fitz.FileDataError, RuntimeError) as exc:
        raise ValidationError("This file is not a readable PDF.") from exc

    output = ctx.workdir / "signed.pdf"
    with document:
        if document.is_encrypted:
            raise ValidationError("This PDF is password protected. Unlock it first.")
        if document.page_count == 0:
            raise ValidationError("This PDF has no pages.")

        page_num = _page_number(ctx.options, document.page_count)
        page = document[page_num - 1]
        rotation = page.rotation
        visible = page.rect

        sig_w = visible.width * width_frac
        sig_h = sig_w * aspect
        if sig_h > visible.height * 0.5:
            sig_h = visible.height * 0.5
            sig_w = sig_h / aspect

        x0 = min(max(0.0, visible.width * x_frac), max(0.0, visible.width - sig_w))
        y0 = min(max(0.0, visible.height * y_frac), max(0.0, visible.height - sig_h))

        ctx.progress(55, "stamping")
        sheet = fitz.open()
        try:
            sheet_page = sheet.new_page(width=visible.width, height=visible.height)
            sheet_page.insert_image(
                fitz.Rect(x0, y0, x0 + sig_w, y0 + sig_h),
                stream=png_bytes,
            )
            page.set_rotation(0)
            page.show_pdf_page(page.rect, sheet, 0, overlay=True, rotate=rotation)
            page.set_rotation(rotation)
        finally:
            sheet.close()

        ctx.progress(85, "writing")
        document.save(output, garbage=3, deflate=True)

    return OperationResult(
        output,
        f"{_stem(ctx.original_names[0])}-signed.pdf",
        {"signedPage": page_num},
    )
