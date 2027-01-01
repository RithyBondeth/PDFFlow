"""True permanent PDF redaction.

Unlike drawing an opaque rectangle over a page (which leaves the underlying
text selectable and copyable), PyMuPDF's ``apply_redactions`` permanently
removes text characters and blanks image pixels inside every redacted region,
and ``garbage=4, clean=True`` purges unreferenced objects from the output bytes.
"""

from __future__ import annotations

import math
import re

import fitz  # PyMuPDF

from app.core.errors import ValidationError
from app.worker.operations import OperationContext, OperationResult, register
from app.worker.operations.pdf_ops import _stem

MAX_REGIONS = 200
MAX_TERMS = 20
MAX_TERM_LENGTH = 100

FILL_COLORS = {
    "black": (0.0, 0.0, 0.0),
    "white": (1.0, 1.0, 1.0),
}

PATTERNS: dict[str, re.Pattern[str]] = {
    "email": re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    "phone": re.compile(
        r"(?<!\d)(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{2,4}\)?[\s.-]?)\d{3,4}[\s.-]?\d{3,4}(?!\d)"
    ),
    "credit_card": re.compile(r"\b(?:\d[ -]*?){13,19}\b"),
    "ssn": re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
}


def _fraction(value: object, name: str, low: float, high: float) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValidationError(f"Invalid redaction {name}.")
    number = float(value)
    if not math.isfinite(number) or not low <= number <= high:
        raise ValidationError(f"Invalid redaction {name}.")
    return number


def _parse_regions(value: object, page_count: int) -> list[dict[str, float | int]]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValidationError("Redaction regions must be a list.")
    if len(value) > MAX_REGIONS:
        raise ValidationError(f"At most {MAX_REGIONS} redaction boxes are supported.")

    parsed: list[dict[str, float | int]] = []
    for item in value:
        if not isinstance(item, dict):
            raise ValidationError("Invalid redaction region.")
        page = item.get("page")
        if type(page) is not int or not 1 <= page <= page_count:
            raise ValidationError(
                f"A redaction box is out of range — this document has {page_count} pages."
            )
        x = _fraction(item.get("x"), "x", 0.0, 1.0)
        y = _fraction(item.get("y"), "y", 0.0, 1.0)
        width = _fraction(item.get("width"), "width", 0.005, 1.0)
        height = _fraction(item.get("height"), "height", 0.005, 1.0)
        parsed.append(
            {"page": page, "x": x, "y": y, "width": width, "height": height}
        )
    return parsed


def _parse_patterns(value: object) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValidationError("Redaction patterns must be a list.")
    selected: list[str] = []
    for item in value:
        if not isinstance(item, str) or item not in PATTERNS:
            raise ValidationError("Unsupported redaction pattern.")
        if item not in selected:
            selected.append(item)
    return selected


def _parse_terms(value: object) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValidationError("Redaction terms must be a list.")
    if len(value) > MAX_TERMS:
        raise ValidationError(f"Enter at most {MAX_TERMS} redaction terms.")
    terms: list[str] = []
    for item in value:
        if not isinstance(item, str):
            raise ValidationError("Redaction terms must be text.")
        cleaned = item.strip()
        if not cleaned:
            continue
        if len(cleaned) > MAX_TERM_LENGTH:
            raise ValidationError(
                f"Keep each redaction term to {MAX_TERM_LENGTH} characters or fewer."
            )
        if cleaned not in terms:
            terms.append(cleaned)
    return terms


@register("redact")
def redact(ctx: OperationContext) -> OperationResult:
    fill_key = ctx.options.get("fillColor", "black")
    if fill_key not in FILL_COLORS:
        raise ValidationError("Fill color must be black or white.")
    fill_rgb = FILL_COLORS[fill_key]

    patterns = _parse_patterns(ctx.options.get("patterns"))
    terms = _parse_terms(ctx.options.get("terms"))

    try:
        document = fitz.open(ctx.inputs[0])
    except (fitz.FileDataError, RuntimeError) as exc:
        raise ValidationError("This file is not a readable PDF.") from exc

    output = ctx.workdir / "redacted.pdf"
    total_redactions = 0
    redacted_pages: set[int] = set()

    with document:
        if document.is_encrypted:
            raise ValidationError("This PDF is password protected. Unlock it first.")
        if document.page_count == 0:
            raise ValidationError("This PDF has no pages.")

        regions = _parse_regions(ctx.options.get("regions"), document.page_count)
        if not regions and not patterns and not terms:
            raise ValidationError(
                "Draw at least one redaction box or choose a pattern or word to redact."
            )

        regions_by_page: dict[int, list[dict[str, float | int]]] = {}
        for region in regions:
            regions_by_page.setdefault(int(region["page"]) - 1, []).append(region)

        page_count = document.page_count
        for index in range(page_count):
            page = document[index]
            page_hits = 0

            # 1. Manual drawn boxes (converted from visible-page fractions).
            visible = page.rect
            for region in regions_by_page.get(index, ()):
                x0 = visible.x0 + visible.width * float(region["x"])
                y0 = visible.y0 + visible.height * float(region["y"])
                x1 = min(visible.x1, x0 + visible.width * float(region["width"]))
                y1 = min(visible.y1, y0 + visible.height * float(region["height"]))
                if x1 > x0 and y1 > y0:
                    page.add_redact_annot(fitz.Rect(x0, y0, x1, y1), fill=fill_rgb)
                    page_hits += 1

            # 2. Regex pattern matches on page text.
            if patterns:
                page_text = page.get_text("text")
                matched_strings: set[str] = set()
                for pattern_key in patterns:
                    for match in PATTERNS[pattern_key].findall(page_text):
                        candidate = match.strip()
                        if candidate:
                            matched_strings.add(candidate)
                for text_hit in matched_strings:
                    for rect in page.search_for(text_hit):
                        page.add_redact_annot(rect, fill=fill_rgb)
                        page_hits += 1

            # 3. Explicit terms (case-insensitive search in PyMuPDF).
            for term in terms:
                for rect in page.search_for(term):
                    page.add_redact_annot(rect, fill=fill_rgb)
                    page_hits += 1

            if page_hits > 0:
                page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_PIXELS)
                total_redactions += page_hits
                redacted_pages.add(index + 1)

            ctx.progress(30 + int(55 * (index + 1) / page_count), "redacting")

        document.save(output, garbage=4, deflate=True, clean=True)

    return OperationResult(
        output,
        f"{_stem(ctx.original_names[0])}-redacted.pdf",
        {
            "redactions": total_redactions,
            "redactedPages": len(redacted_pages),
        },
    )
