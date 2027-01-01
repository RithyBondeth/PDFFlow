"""Visual and text PDF comparison.

Accepts two PDFs (Original vs Revised) and produces a side-by-side landscape
diff PDF. Removed words are highlighted in red on the left page, added words in
green on the right page, and pixel-level visual differences can be tinted in
amber for scanned or diagram-heavy documents.
"""

from __future__ import annotations

import difflib
import io

import fitz  # PyMuPDF
from PIL import Image, ImageChops

from app.core.errors import ValidationError
from app.worker.operations import OperationContext, OperationResult, register
from app.worker.operations.pdf_ops import _stem

MODES = ("both", "text", "visual")
_RED = (0.90, 0.20, 0.20)
_GREEN = (0.12, 0.68, 0.34)
_AMBER_RGBA = (245, 158, 11, 115)
_HEADER_BG = (0.96, 0.96, 0.97)
_BORDER = (0.82, 0.83, 0.86)
_INK = (0.15, 0.16, 0.20)
_MUTED = (0.45, 0.47, 0.52)
_DIFF_DPI = 96
_PIXEL_THRESHOLD = 20


def _highlight_rects(
    page: fitz.Page, rects: list[fitz.Rect], color: tuple[float, float, float]
) -> None:
    if not rects:
        return
    shape = page.new_shape()
    for rect in rects:
        shape.draw_rect(rect)
    shape.finish(color=color, fill=color, fill_opacity=0.26, width=0.5)
    shape.commit(overlay=True)


def _diff_words(
    page1: fitz.Page, page2: fitz.Page
) -> tuple[list[fitz.Rect], list[fitz.Rect], int, int]:
    words1 = page1.get_text("words")
    words2 = page2.get_text("words")
    tokens1 = [str(w[4]) for w in words1]
    tokens2 = [str(w[4]) for w in words2]

    matcher = difflib.SequenceMatcher(None, tokens1, tokens2, autojunk=False)
    removed_rects: list[fitz.Rect] = []
    added_rects: list[fitz.Rect] = []
    removed_count = 0
    added_count = 0

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag in ("delete", "replace"):
            for word in words1[i1:i2]:
                removed_rects.append(fitz.Rect(word[0], word[1], word[2], word[3]))
                removed_count += 1
        if tag in ("insert", "replace"):
            for word in words2[j1:j2]:
                added_rects.append(fitz.Rect(word[0], word[1], word[2], word[3]))
                added_count += 1

    return removed_rects, added_rects, removed_count, added_count


def _visual_diff_overlay(page1: fitz.Page, page2: fitz.Page) -> tuple[bytes | None, bool]:
    """Return a transparent RGBA PNG highlighting changed pixels, if any."""
    pix1 = page1.get_pixmap(dpi=_DIFF_DPI, alpha=False)
    pix2 = page2.get_pixmap(dpi=_DIFF_DPI, alpha=False)
    img1 = Image.frombytes("RGB", (pix1.width, pix1.height), pix1.samples)
    img2 = Image.frombytes("RGB", (pix2.width, pix2.height), pix2.samples)

    if img1.size != img2.size:
        target_w = max(img1.width, img2.width)
        target_h = max(img1.height, img2.height)
        canvas1 = Image.new("RGB", (target_w, target_h), (255, 255, 255))
        canvas2 = Image.new("RGB", (target_w, target_h), (255, 255, 255))
        canvas1.paste(img1, (0, 0))
        canvas2.paste(img2, (0, 0))
        img1, img2 = canvas1, canvas2

    diff_gray = ImageChops.difference(img1, img2).convert("L")
    mask = diff_gray.point(lambda px: 255 if px > _PIXEL_THRESHOLD else 0)
    if mask.getbbox() is None:
        return None, False

    overlay = Image.new("RGBA", img2.size, (0, 0, 0, 0))
    tint = Image.new("RGBA", img2.size, _AMBER_RGBA)
    overlay.paste(tint, (0, 0), mask)
    buf = io.BytesIO()
    overlay.save(buf, format="PNG", optimize=True)
    return buf.getvalue(), True


def _stamp_page_into_slot(
    out_page: fitz.Page,
    slot: fitz.Rect,
    source_doc: fitz.Document,
    page_index: int,
    overlay_png: bytes | None = None,
) -> None:
    out_page.draw_rect(slot, color=_BORDER, width=0.75)
    out_page.show_pdf_page(slot, source_doc, page_index, keep_proportion=True)
    if overlay_png is not None:
        out_page.insert_image(
            slot, stream=overlay_png, keep_proportion=True, overlay=True
        )


@register("compare")
def compare(ctx: OperationContext) -> OperationResult:
    if len(ctx.inputs) != 2:
        raise ValidationError("Select exactly two PDFs to compare.")

    mode = ctx.options.get("mode", "both")
    if mode not in MODES:
        raise ValidationError("Comparison mode must be both, text or visual.")

    try:
        doc1 = fitz.open(ctx.inputs[0])
        doc2 = fitz.open(ctx.inputs[1])
    except (fitz.FileDataError, RuntimeError) as exc:
        raise ValidationError("One of the files is not a readable PDF.") from exc

    name1 = ctx.original_names[0]
    name2 = ctx.original_names[1]
    output = ctx.workdir / "diff.pdf"

    changed_pages = 0
    total_added = 0
    total_removed = 0

    with doc1, doc2:
        if doc1.is_encrypted or doc2.is_encrypted:
            raise ValidationError("Unlock both PDFs before comparing them.")
        if doc1.page_count == 0 or doc2.page_count == 0:
            raise ValidationError("Both PDFs must have at least one page.")

        total_pages = max(doc1.page_count, doc2.page_count)
        out_doc = fitz.open()
        try:
            for index in range(total_pages):
                p1 = doc1[index] if index < doc1.page_count else None
                p2 = doc2[index] if index < doc2.page_count else None

                page_changed = False
                overlay_png: bytes | None = None
                removed_here = 0
                added_here = 0

                if p1 is not None and p2 is not None:
                    if mode in ("both", "text"):
                        rem_rects, add_rects, removed_here, added_here = _diff_words(
                            p1, p2
                        )
                        _highlight_rects(p1, rem_rects, _RED)
                        _highlight_rects(p2, add_rects, _GREEN)
                        total_removed += removed_here
                        total_added += added_here
                        if removed_here or added_here:
                            page_changed = True
                    if mode in ("both", "visual"):
                        overlay_png, has_visual = _visual_diff_overlay(p1, p2)
                        if has_visual:
                            page_changed = True
                        # In "both" mode, keep text highlights crisp when text diff
                        # already caught the changes; apply visual tint when visual
                        # mode is explicit or when visual-only edits (images/scans) exist.
                        if mode == "both" and (removed_here or added_here):
                            overlay_png = None
                else:
                    page_changed = True

                if page_changed:
                    changed_pages += 1

                # Build a side-by-side landscape sheet with header bar.
                ref_rect = (p1 or p2).rect  # type: ignore[union-attr]
                margin = 24.0
                gap = 18.0
                header_h = 36.0
                slot_w = max(240.0, ref_rect.width)
                slot_h = max(300.0, ref_rect.height)
                sheet_w = margin * 2 + slot_w * 2 + gap
                sheet_h = margin * 2 + header_h + slot_h

                sheet = out_doc.new_page(width=sheet_w, height=sheet_h)
                sheet.draw_rect(
                    fitz.Rect(0, 0, sheet_w, header_h + 12),
                    color=_BORDER,
                    fill=_HEADER_BG,
                    width=0.5,
                )

                status = "Changed" if page_changed else "Identical"
                if p1 is None:
                    status = "Added page"
                elif p2 is None:
                    status = "Removed page"

                sheet.insert_text(
                    fitz.Point(margin, 28),
                    f"Page {index + 1} of {total_pages}  ·  {status}",
                    fontname="hebo",
                    fontsize=11,
                    color=_INK,
                )
                sheet.insert_text(
                    fitz.Point(margin + slot_w + gap, 28),
                    "Red = Removed   ·   Green = Added   ·   Amber = Visual change",
                    fontname="helv",
                    fontsize=9,
                    color=_MUTED,
                )

                left_slot = fitz.Rect(
                    margin, header_h + margin, margin + slot_w, header_h + margin + slot_h
                )
                right_slot = fitz.Rect(
                    margin + slot_w + gap,
                    header_h + margin,
                    margin + slot_w * 2 + gap,
                    header_h + margin + slot_h,
                )

                if p1 is not None:
                    _stamp_page_into_slot(sheet, left_slot, doc1, index)
                else:
                    sheet.draw_rect(left_slot, color=_BORDER, width=0.75)
                    sheet.insert_text(
                        fitz.Point(left_slot.x0 + 24, left_slot.y0 + 40),
                        "(No matching page in original)",
                        fontname="helv",
                        fontsize=11,
                        color=_MUTED,
                    )

                if p2 is not None:
                    _stamp_page_into_slot(
                        sheet, right_slot, doc2, index, overlay_png=overlay_png
                    )
                else:
                    sheet.draw_rect(right_slot, color=_BORDER, width=0.75)
                    sheet.insert_text(
                        fitz.Point(right_slot.x0 + 24, right_slot.y0 + 40),
                        "(Page removed in revised document)",
                        fontname="helv",
                        fontsize=11,
                        color=_MUTED,
                    )

                ctx.progress(30 + int(60 * (index + 1) / total_pages), "comparing")

            out_doc.save(output, garbage=3, deflate=True)
        finally:
            out_doc.close()

    return OperationResult(
        output,
        f"{_stem(name1)}-vs-{_stem(name2)}-diff.pdf",
        {
            "totalPages": total_pages,
            "changedPages": changed_pages,
            "wordsAdded": total_added,
            "wordsRemoved": total_removed,
            "mode": mode,
        },
    )
