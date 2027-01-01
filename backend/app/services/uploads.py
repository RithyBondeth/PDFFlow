"""Shared helpers for turning validated files into an UploadResponse.

Both ``POST /api/upload`` and ``POST /api/jobs/{id}/continue`` produce new
``FileRecord`` entries in temporary storage and tell the client which tools fit
them. Keeping the inspection and catalog filtering here guarantees both paths
apply the exact same rules (including encryption detection and Organize's page
cap).
"""

from __future__ import annotations

from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.core.errors import ValidationError
from app.models.file_record import FileRecord
from app.schemas.job import FileOut, UploadResponse
from app.services import operations, validation


def inspect_stored_file(
    stored_path: Path, kind: validation.FileKind
) -> tuple[int | None, bool]:
    """Validate the stored file's structure and return ``(page_count, encrypted)``."""
    page_count: int | None = None
    encrypted = False
    if kind.family == "pdf":
        try:
            with stored_path.open("rb") as pdf:
                reader = PdfReader(pdf, strict=False)
                # Accepted, but its pages cannot be read without the password,
                # so it is flagged and routed to Unlock only.
                encrypted = reader.is_encrypted
                if not encrypted:
                    page_count = len(reader.pages)
        except (PdfReadError, OSError) as exc:
            raise ValidationError("This file is not a readable PDF.") from exc
        if page_count == 0:
            raise ValidationError("This PDF has no pages.")
    elif kind.family == "office":
        validation.validate_office_document(stored_path, kind.extension)
    elif kind.family == "image":
        validation.validate_image(stored_path, kind.extension)
    return page_count, encrypted


def available_operations(records: list[FileRecord]) -> list[dict]:
    """Return the subset of the tool catalog that can act on ``records``."""
    families = [validation.family_of(record.mime_type) for record in records]
    return [
        op.as_dict()
        for op in operations.CATALOG
        if op.fits(families)
        and all(record.encrypted == op.requires_encrypted for record in records)
        and (
            op.key != "organize"
            or all(
                record.page_count is not None
                and record.page_count <= operations.MAX_ORGANIZED_PAGES
                for record in records
            )
        )
    ]


def build_upload_response(records: list[FileRecord]) -> UploadResponse:
    return UploadResponse(
        files=[
            FileOut(
                id=record.id,
                original_name=record.original_name,
                size=record.size,
                mime_type=record.mime_type,
                family=validation.family_of(record.mime_type),
                page_count=record.page_count,
                encrypted=record.encrypted,
                expires_at=record.expires_at,
            )
            for record in records
        ],
        available_operations=available_operations(records),
    )
