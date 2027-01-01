import logging
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, File, Request, Response, UploadFile
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import ValidationError
from app.db.session import get_db
from app.models.file_record import FileRecord
from app.schemas.job import UploadResponse
from app.services import storage, uploads, validation
from app.services.rate_limit import limiter

router = APIRouter(tags=["upload"])
logger = logging.getLogger(__name__)


@router.post(
    "/upload",
    response_model=UploadResponse,
    summary="Upload one or more files into temporary storage",
    description=(
        "Files are stored under a generated UUID name and deleted automatically "
        "after the configured TTL. The response lists the tools that can act on "
        "what was uploaded."
    ),
)
@limiter.limit(settings.rate_limit_uploads)
async def upload(
    request: Request,
    response: Response,  # slowapi injects rate-limit headers into this
    db: Session = Depends(get_db),
    files: list[UploadFile] = File(...),
) -> UploadResponse:
    if not files:
        raise ValidationError("No file was provided.")
    if len(files) > settings.max_files_per_job:
        raise ValidationError(
            f"At most {settings.max_files_per_job} files can be uploaded at once."
        )

    expires_at = datetime.now(UTC) + timedelta(minutes=settings.file_ttl_minutes)
    saved: list[FileRecord] = []
    stored_names: list[str] = []

    try:
        for upload_file in files:
            header = await upload_file.read(validation.SNIFF_BYTES)
            kind = validation.classify(upload_file.filename, header)
            await upload_file.seek(0)

            stored_name, size = storage.save_stream(
                upload_file.file, extension=kind.extension
            )
            stored_names.append(stored_name)
            stored_path = storage.resolve("uploads", stored_name)
            page_count, encrypted = uploads.inspect_stored_file(stored_path, kind)
            record = FileRecord(
                original_name=validation.safe_display_name(upload_file.filename),
                stored_name=stored_name,
                size=size,
                mime_type=kind.mime_type,
                page_count=page_count,
                encrypted=encrypted,
                expires_at=expires_at,
            )
            db.add(record)
            saved.append(record)
        db.commit()
    except Exception:
        db.rollback()
        for stored_name in stored_names:
            storage.delete("uploads", stored_name)
        raise

    for record in saved:
        db.refresh(record)

    logger.info("files_uploaded", extra={"count": len(saved)})

    return uploads.build_upload_response(saved)
