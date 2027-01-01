"""Reverse PDF conversions: PDF to Markdown/Text and PDF to Word (.docx).

Uses PyMuPDF's structured text extraction (``get_text("dict")``) to infer
headings from relative font sizes and preserve bold/italic emphasis and
embedded images without heavyweight external runtimes.
"""

from __future__ import annotations

import io
import statistics
from typing import Any

import fitz  # PyMuPDF
from docx import Document as DocxDocument
from docx.shared import Inches, Pt

from app.core.errors import ValidationError
from app.worker.operations import OperationContext, OperationResult, register
from app.worker.operations.batch import run_batch
from app.worker.operations.pageranges import parse as parse_pages
from app.worker.operations.pdf_ops import _stem

_TEXT_FORMATS = ("markdown", "text")
_BULLET_PREFIXES = ("• ", "▪ ", "◦ ", "● ", "– ", "— ")


def _median_font_size(document: fitz.Document, targets: list[int]) -> float:
    sizes: list[float] = []
    for index in targets:
        raw = document[index].get_text("dict")
        for block in raw.get("blocks", []):
            if block.get("type") != 0:
                continue
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    text = str(span.get("text", "")).strip()
                    size = float(span.get("size", 0))
                    if text and size > 0:
                        sizes.append(size)
    return statistics.median(sizes) if sizes else 11.0


def _heading_level(max_size: float, body_size: float) -> int:
    if body_size <= 0:
        return 0
    ratio = max_size / body_size
    if ratio >= 1.6:
        return 1
    if ratio >= 1.32:
        return 2
    if ratio >= 1.16:
        return 3
    return 0


def _format_md_span(text: str, flags: int) -> str:
    stripped = text.strip()
    if not stripped:
        return text
    is_bold = bool(flags & 16)
    is_italic = bool(flags & 2)
    leading = text[: len(text) - len(text.lstrip())]
    trailing = text[len(text.rstrip()) :]
    if is_bold and is_italic:
        wrapped = f"***{stripped}***"
    elif is_bold:
        wrapped = f"**{stripped}**"
    elif is_italic:
        wrapped = f"*{stripped}*"
    else:
        wrapped = stripped
    return f"{leading}{wrapped}{trailing}"


def _page_to_markdown(page: fitz.Page, body_size: float) -> str:
    raw = page.get_text("dict")
    chunks: list[str] = []
    for block in raw.get("blocks", []):
        if block.get("type") != 0:
            continue
        lines_out: list[str] = []
        max_size = 0.0
        plain_parts: list[str] = []
        for line in block.get("lines", []):
            span_parts: list[str] = []
            for span in line.get("spans", []):
                text = str(span.get("text", ""))
                if not text:
                    continue
                size = float(span.get("size", 0))
                if text.strip():
                    max_size = max(max_size, size)
                    plain_parts.append(text)
                span_parts.append(_format_md_span(text, int(span.get("flags", 0))))
            joined = "".join(span_parts).strip()
            if joined:
                lines_out.append(joined)
        if not lines_out:
            continue
        plain_block = " ".join(" ".join(plain_parts).split())
        level = _heading_level(max_size, body_size) if len(plain_block) <= 140 else 0
        if level:
            chunks.append(f"{'#' * level} {plain_block}")
        else:
            normalized_lines: list[str] = []
            for ln in lines_out:
                for prefix in _BULLET_PREFIXES:
                    if ln.startswith(prefix):
                        ln = f"- {ln[len(prefix):].lstrip()}"
                        break
                normalized_lines.append(ln)
            chunks.append("\n".join(normalized_lines))
    return "\n\n".join(chunks)


def _pdf_to_text_one(ctx: OperationContext) -> OperationResult:
    fmt = ctx.options.get("format", "markdown")
    if fmt not in _TEXT_FORMATS:
        raise ValidationError("Output format must be markdown or text.")
    include_breaks = ctx.options.get("includePageBreaks", True)
    if not isinstance(include_breaks, bool):
        raise ValidationError("Page break option must be true or false.")

    try:
        document = fitz.open(ctx.inputs[0])
    except (fitz.FileDataError, RuntimeError) as exc:
        raise ValidationError("This file is not a readable PDF.") from exc

    ext = ".md" if fmt == "markdown" else ".txt"
    output = ctx.workdir / f"extracted{ext}"

    with document:
        if document.is_encrypted:
            raise ValidationError("This PDF is password protected. Unlock it first.")
        if document.page_count == 0:
            raise ValidationError("This PDF has no pages.")

        targets = parse_pages(ctx.options.get("pages"), document.page_count)
        body_size = _median_font_size(document, targets) if fmt == "markdown" else 11.0
        pages_out: list[str] = []

        for offset, index in enumerate(targets, start=1):
            page = document[index]
            if fmt == "markdown":
                content = _page_to_markdown(page, body_size)
                if include_breaks and len(targets) > 1:
                    header = f"<!-- Page {index + 1} -->\n\n"
                    pages_out.append(f"{header}{content}" if content else header.strip())
                elif content:
                    pages_out.append(content)
            else:
                content = page.get_text("text", sort=True).strip()
                if include_breaks and len(targets) > 1:
                    pages_out.append(f"--- Page {index + 1} ---\n\n{content}".strip())
                elif content:
                    pages_out.append(content)
            ctx.progress(30 + int(60 * offset / len(targets)), "converting")

        separator = "\n\n---\n\n" if (fmt == "markdown" and include_breaks) else "\n\n"
        final_text = separator.join(pages_out).strip() + "\n"
        output.write_text(final_text, encoding="utf-8")

    return OperationResult(
        output,
        f"{_stem(ctx.original_names[0])}{ext}",
        {"format": fmt, "pageCount": len(targets)},
    )


@register("pdf_to_text")
def pdf_to_text(ctx: OperationContext) -> OperationResult:
    return run_batch(ctx, _pdf_to_text_one, zip_stem="extracted-text", stage="converting")


def _add_docx_block(
    docx_doc: Any, block: dict[str, Any], body_size: float
) -> None:
    block_type = block.get("type")
    if block_type == 1:
        image_bytes = block.get("image")
        if isinstance(image_bytes, bytes) and image_bytes:
            try:
                docx_doc.add_picture(io.BytesIO(image_bytes), width=Inches(5.5))
            except Exception:
                # Skip unsupported image encodings rather than failing the document.
                return
        return

    if block_type != 0:
        return

    spans: list[tuple[str, float, int]] = []
    max_size = 0.0
    plain_parts: list[str] = []
    for line in block.get("lines", []):
        for span in line.get("spans", []):
            text = str(span.get("text", ""))
            if not text:
                continue
            size = float(span.get("size", body_size))
            flags = int(span.get("flags", 0))
            if text.strip():
                max_size = max(max_size, size)
                plain_parts.append(text)
            spans.append((text, size, flags))
        spans.append((" ", body_size, 0))

    plain_text = " ".join(" ".join(plain_parts).split())
    if not plain_text:
        return

    level = _heading_level(max_size, body_size) if len(plain_text) <= 140 else 0
    if level:
        docx_doc.add_heading(plain_text, level=level)
        return

    paragraph = docx_doc.add_paragraph()
    for text, size, flags in spans:
        run = paragraph.add_run(text)
        run.bold = bool(flags & 16)
        run.italic = bool(flags & 2)
        if 6.0 <= size <= 48.0:
            run.font.size = Pt(round(size, 1))


def _pdf_to_word_one(ctx: OperationContext) -> OperationResult:
    include_images = ctx.options.get("includeImages", True)
    if not isinstance(include_images, bool):
        raise ValidationError("Include images option must be true or false.")

    try:
        document = fitz.open(ctx.inputs[0])
    except (fitz.FileDataError, RuntimeError) as exc:
        raise ValidationError("This file is not a readable PDF.") from exc

    output = ctx.workdir / "converted.docx"
    with document:
        if document.is_encrypted:
            raise ValidationError("This PDF is password protected. Unlock it first.")
        if document.page_count == 0:
            raise ValidationError("This PDF has no pages.")

        targets = parse_pages(ctx.options.get("pages"), document.page_count)
        body_size = _median_font_size(document, targets)
        docx_doc = DocxDocument()

        for offset, index in enumerate(targets, start=1):
            page = document[index]
            raw = page.get_text("dict")
            for block in raw.get("blocks", []):
                if block.get("type") == 1 and not include_images:
                    continue
                _add_docx_block(docx_doc, block, body_size)
            if offset < len(targets):
                docx_doc.add_page_break()
            ctx.progress(30 + int(60 * offset / len(targets)), "converting")

        docx_doc.save(str(output))

    return OperationResult(
        output,
        f"{_stem(ctx.original_names[0])}.docx",
        {"pageCount": len(targets), "includeImages": include_images},
    )


@register("pdf_to_word")
def pdf_to_word(ctx: OperationContext) -> OperationResult:
    return run_batch(ctx, _pdf_to_word_one, zip_stem="converted-docx", stage="converting")
