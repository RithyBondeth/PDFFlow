"""Metadata sanitization: strip identifying document properties and XMP streams.

Rewrites the PDF with garbage collection and stream cleaning so removed Info
dictionary entries, XMP XML packets and incremental edit history are purged
from the output bytes rather than merely hidden by a new xref table.
"""

from __future__ import annotations

import fitz  # PyMuPDF

from app.core.errors import ValidationError
from app.worker.operations import OperationContext, OperationResult, register
from app.worker.operations.batch import run_batch
from app.worker.operations.pdf_ops import _stem

# Standard Info dictionary keys that PyMuPDF exposes via Document.metadata
# (excluding technical fields like "format" and "encryption").
_INFO_KEYS = (
    "title",
    "author",
    "subject",
    "keywords",
    "creator",
    "producer",
    "creationDate",
    "modDate",
    "trapped",
)


def _strip_one(ctx: OperationContext) -> OperationResult:
    source = ctx.inputs[0]
    try:
        document = fitz.open(source)
    except (fitz.FileDataError, RuntimeError) as exc:
        raise ValidationError("This file is not a readable PDF.") from exc

    output = ctx.workdir / "clean.pdf"
    with document:
        if document.is_encrypted:
            raise ValidationError("This PDF is password protected. Unlock it first.")
        if document.page_count == 0:
            raise ValidationError("This PDF has no pages.")

        meta = document.metadata or {}
        removed_fields = sum(1 for key in _INFO_KEYS if bool(meta.get(key)))
        removed_xmp = bool(document.get_xml_metadata())

        ctx.progress(45, "cleaning")
        document.set_metadata({})
        document.del_xml_metadata()
        # Also remove any catalog-level PieceInfo (application-private metadata).
        catalog_xref = document.pdf_catalog()
        if catalog_xref:
            document.xref_set_key(catalog_xref, "PieceInfo", "null")

        ctx.progress(80, "writing")
        document.save(
            output,
            garbage=4,
            deflate=True,
            clean=True,
        )

    return OperationResult(
        output,
        f"{_stem(ctx.original_names[0])}-clean.pdf",
        {
            "removedFields": removed_fields,
            "removedXmp": removed_xmp,
        },
    )


@register("strip_metadata")
def strip_metadata(ctx: OperationContext) -> OperationResult:
    return run_batch(ctx, _strip_one, zip_stem="clean-pdfs", stage="cleaning")
