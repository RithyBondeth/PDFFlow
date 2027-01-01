"""Core PDF operations.

pypdf handles page-level structure (merge, split, extract, rotate); PyMuPDF
handles rendering and rewriting for compression. Both are pure-Python-facing
libraries with no shell-out, so no user input ever reaches a command line.
"""

from __future__ import annotations

import io
import logging
import zipfile
from pathlib import Path

import fitz  # PyMuPDF
from PIL import Image
from pypdf import PdfReader, PdfWriter
from pypdf.errors import PdfReadError

from app.core.errors import ValidationError
from app.services.operations import organization_plan
from app.worker.operations import OperationContext, OperationResult, register
from app.worker.operations.batch import run_batch
from app.worker.operations.pageranges import parse as parse_pages

logger = logging.getLogger(__name__)


def _open(path: Path) -> PdfReader:
    try:
        reader = PdfReader(str(path), strict=False)
    except PdfReadError as exc:
        raise ValidationError("This file is not a readable PDF.") from exc
    if reader.is_encrypted:
        raise ValidationError("This PDF is password protected. Unlock it first.")
    if len(reader.pages) == 0:
        raise ValidationError("This PDF has no pages.")
    return reader


def _stem(name: str) -> str:
    return Path(name).stem or "document"


@register("merge")
def merge(ctx: OperationContext) -> OperationResult:
    if len(ctx.inputs) < 2:
        raise ValidationError("Select at least two PDFs to merge.")

    writer = PdfWriter()
    total = len(ctx.inputs)
    for index, path in enumerate(ctx.inputs):
        reader = _open(path)
        for page in reader.pages:
            writer.add_page(page)
        ctx.progress(30 + int(50 * (index + 1) / total), "merging")

    output = ctx.workdir / "merged.pdf"
    with output.open("wb") as fh:
        writer.write(fh)
    return OperationResult(
        output, "merged.pdf", {"pageCount": len(writer.pages), "fileCount": total}
    )


@register("extract_pages")
def extract_pages(ctx: OperationContext) -> OperationResult:
    reader = _open(ctx.inputs[0])
    indices = parse_pages(ctx.options.get("pages"), len(reader.pages))

    writer = PdfWriter()
    for index in indices:
        writer.add_page(reader.pages[index])
    ctx.progress(80, "writing")

    output = ctx.workdir / "extracted.pdf"
    with output.open("wb") as fh:
        writer.write(fh)
    name = f"{_stem(ctx.original_names[0])}-pages.pdf"
    return OperationResult(output, name, {"pageCount": len(indices)})


def _rotate_one(ctx: OperationContext) -> OperationResult:
    angle = ctx.options.get("angle", 90)
    if angle not in (90, 180, 270):
        raise ValidationError("Rotation must be 90, 180 or 270 degrees.")

    reader = _open(ctx.inputs[0])
    targets = set(parse_pages(ctx.options.get("pages"), len(reader.pages)))

    writer = PdfWriter()
    for index, page in enumerate(reader.pages):
        if index in targets:
            page.rotate(angle)
        writer.add_page(page)
    ctx.progress(80, "writing")

    output = ctx.workdir / "rotated.pdf"
    with output.open("wb") as fh:
        writer.write(fh)
    name = f"{_stem(ctx.original_names[0])}-rotated.pdf"
    return OperationResult(output, name, {"rotatedPages": len(targets), "angle": angle})


@register("rotate")
def rotate(ctx: OperationContext) -> OperationResult:
    return run_batch(ctx, _rotate_one, zip_stem="rotated-pdfs", stage="writing")


@register("organize")
def organize(ctx: OperationContext) -> OperationResult:
    reader = _open(ctx.inputs[0])
    source_count = len(reader.pages)
    pages = organization_plan(ctx.options.get("pages"), source_count)

    writer = PdfWriter()
    for position, item in enumerate(pages, start=1):
        # PdfWriter clones the source page. Rotate that clone so duplicating one
        # source page with different rotations cannot mutate the later copies.
        writer.add_page(reader.pages[item["source"] - 1])
        if item["rotation"]:
            writer.pages[-1].rotate(item["rotation"])
        ctx.progress(30 + int(50 * position / len(pages)), "organizing")

    output = ctx.workdir / "organized.pdf"
    with output.open("wb") as fh:
        writer.write(fh)
    name = f"{_stem(ctx.original_names[0])}-organized.pdf"
    return OperationResult(
        output,
        name,
        {"pageCount": len(pages), "sourcePageCount": source_count},
    )


@register("split")
def split(ctx: OperationContext) -> OperationResult:
    reader = _open(ctx.inputs[0])
    page_count = len(reader.pages)
    mode = ctx.options.get("mode", "every_page")
    stem = _stem(ctx.original_names[0])

    if mode == "ranges":
        groups = _explicit_groups(ctx.options.get("ranges"), page_count)
    elif mode == "every_page":
        groups = [[index] for index in range(page_count)]
    else:
        raise ValidationError("Unknown split mode.")

    output = ctx.workdir / "split.zip"
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for position, indices in enumerate(groups, start=1):
            writer = PdfWriter()
            for index in indices:
                writer.add_page(reader.pages[index])
            part = ctx.workdir / f"part-{position}.pdf"
            with part.open("wb") as fh:
                writer.write(fh)
            archive.write(part, arcname=f"{stem}-{position}.pdf")
            part.unlink(missing_ok=True)
            ctx.progress(30 + int(60 * position / len(groups)), "splitting")

    return OperationResult(output, f"{stem}-split.zip", {"partCount": len(groups)})


def _explicit_groups(expression: str | None, page_count: int) -> list[list[int]]:
    """Each comma-separated token becomes its own output document."""
    if not expression or not expression.strip():
        raise ValidationError("Enter at least one page range, for example 1-3,5.")
    groups = [
        parse_pages(token, page_count) for token in expression.split(",") if token.strip()
    ]
    if not groups:
        raise ValidationError("Enter at least one page range, for example 1-3,5.")
    return groups


# Target DPI, JPEG quality, and minimum pixel count for in-place image
# downsampling. Text, links, bookmarks and vector graphics are never rasterized.
_COMPRESSION = {
    "low": {"max_dpi": 200, "quality": 85, "min_pixels": 400 * 400},
    "medium": {"max_dpi": 150, "quality": 72, "min_pixels": 200 * 200},
    "high": {"max_dpi": 100, "quality": 55, "min_pixels": 120 * 120},
}
# Skip tiny embedded images (icons, bullets, hairlines) that cost more to
# re-encode than they could ever save.
_MIN_IMAGE_BYTES = 8 * 1024


def _compress_one(ctx: OperationContext) -> OperationResult:
    level = str(ctx.options.get("level", "medium")).lower()
    profile = _COMPRESSION.get(level)
    if profile is None:
        raise ValidationError("Compression level must be low, medium or high.")

    source = ctx.inputs[0]
    original_size = source.stat().st_size
    output = ctx.workdir / "compressed.pdf"

    with fitz.open(source) as document:
        if document.is_encrypted:
            raise ValidationError("This PDF is password protected. Unlock it first.")

        recompressed = _recompress_images(document, profile, ctx)
        ctx.progress(70, "optimizing")

        try:
            document.subset_fonts()
        except Exception:
            # Font subsetting is a best-effort win; quirky fonts should never
            # fail a compression job.
            logger.debug("compress_subset_fonts_skipped", exc_info=True)

        document.save(
            output,
            garbage=4,
            deflate=True,
            deflate_images=True,
            deflate_fonts=True,
            clean=True,
        )

    ctx.progress(90, "finishing")

    # Some documents — already-optimised or very small ones — come out larger
    # than they went in, because rewriting adds structural overhead. Handing
    # the user a bigger file from a tool called "compress" is worse than
    # doing nothing, so keep the original in that case.
    already_optimized = output.stat().st_size >= original_size
    if already_optimized:
        output.unlink(missing_ok=True)
        output.write_bytes(source.read_bytes())
        recompressed = 0

    final_size = output.stat().st_size
    saved = max(0.0, (1 - final_size / original_size) * 100) if original_size else 0.0
    name = f"{_stem(ctx.original_names[0])}-compressed.pdf"
    return OperationResult(
        output,
        name,
        {
            "originalSize": original_size,
            "compressedSize": final_size,
            "percentSaved": round(saved, 1),
            "alreadyOptimized": already_optimized,
            "imagesRecompressed": recompressed,
            "textPreserved": True,
            "level": level,
        },
    )


@register("compress")
def compress(ctx: OperationContext) -> OperationResult:
    return run_batch(ctx, _compress_one, zip_stem="compressed-pdfs", stage="optimizing")


def _recompress_images(
    document: fitz.Document, profile: dict, ctx: OperationContext
) -> int:
    """Downsample and recompress opaque embedded images in-place.

    Measures each image xref's largest rendered bounding box across the whole
    document so a reused image is never scaled down below its largest display
    size. Images with alpha/soft masks are left untouched so transparent logos
    never gain opaque backgrounds.
    """
    placements: dict[int, tuple[int, float, float]] = {}
    for page_index, page in enumerate(document):
        for info in page.get_image_info(xrefs=True):
            xref = info.get("xref", 0)
            if not isinstance(xref, int) or xref <= 0:
                continue
            bbox = info.get("bbox")
            if not bbox or len(bbox) != 4:
                continue
            width_pt = abs(float(bbox[2]) - float(bbox[0]))
            height_pt = abs(float(bbox[3]) - float(bbox[1]))
            if width_pt <= 0 or height_pt <= 0:
                continue
            prev = placements.get(xref)
            if prev is None:
                placements[xref] = (page_index, width_pt, height_pt)
            else:
                placements[xref] = (
                    prev[0],
                    max(prev[1], width_pt),
                    max(prev[2], height_pt),
                )

    if not placements:
        return 0

    recompressed = 0
    total = len(placements)
    max_dpi = profile["max_dpi"]
    quality = profile["quality"]
    min_pixels = profile["min_pixels"]

    for position, (xref, (page_index, width_pt, height_pt)) in enumerate(
        placements.items(), start=1
    ):
        try:
            extracted = document.extract_image(xref)
        except Exception:
            logger.debug("compress_extract_image_skipped", exc_info=True)
            continue
        if not extracted or extracted.get("smask", 0):
            continue
        raw = extracted.get("image")
        if not raw or len(raw) < _MIN_IMAGE_BYTES:
            continue

        orig_w = int(extracted.get("width", 0))
        orig_h = int(extracted.get("height", 0))
        if orig_w <= 0 or orig_h <= 0 or orig_w * orig_h < min_pixels:
            continue

        target_w = max(1, round((width_pt / 72.0) * max_dpi))
        target_h = max(1, round((height_pt / 72.0) * max_dpi))
        new_w = min(orig_w, target_w)
        new_h = min(orig_h, target_h)

        try:
            with Image.open(io.BytesIO(raw)) as img:
                if img.mode in ("RGBA", "LA") or (
                    img.mode == "P" and "transparency" in img.info
                ):
                    continue
                target_mode = "L" if img.mode == "L" else "RGB"
                converted = img.convert(target_mode)
                if new_w < orig_w or new_h < orig_h:
                    converted.thumbnail((new_w, new_h), Image.Resampling.LANCZOS)
                buf = io.BytesIO()
                converted.save(
                    buf,
                    format="JPEG",
                    quality=quality,
                    optimize=True,
                )
                candidate = buf.getvalue()
        except (OSError, ValueError, Image.DecompressionBombError):
            continue

        # Only replace when the re-encoded image saves meaningful bytes.
        if len(candidate) < len(raw) * 0.92:
            try:
                document[page_index].replace_image(xref, stream=candidate)
                recompressed += 1
            except Exception:
                logger.debug("compress_replace_image_skipped", exc_info=True)
                continue

        ctx.progress(20 + int(45 * position / total), "optimizing")

    return recompressed
