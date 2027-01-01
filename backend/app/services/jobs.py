"""Job lifecycle helpers shared by the API and the worker."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import (
    ConflictError,
    ExpiredError,
    NotFoundError,
    UnsupportedFileTypeError,
    ValidationError,
)
from app.core.time import ensure_utc
from app.core.time import now as utc_now
from app.models.file_record import FileRecord
from app.models.job import Job, JobStatus
from app.schemas.job import UploadResponse
from app.services import events, job_secrets, operations, storage, uploads, validation


def _now() -> datetime:
    return utc_now()


def get_job(db: Session, job_id: uuid.UUID) -> Job:
    job = db.get(Job, job_id)
    if job is None:
        raise NotFoundError("This job does not exist or has already been cleaned up.")
    if job.status == JobStatus.expired:
        raise ExpiredError("This job has expired and its files were deleted.")
    return job


def load_files(db: Session, file_ids: list[uuid.UUID]) -> list[FileRecord]:
    """Fetch the requested uploads, preserving the caller's ordering."""
    rows = db.scalars(
        select(FileRecord).where(
            FileRecord.id.in_(file_ids), FileRecord.deleted.is_(False)
        )
    ).all()
    by_id = {row.id: row for row in rows}
    missing = [fid for fid in file_ids if fid not in by_id]
    if missing:
        raise NotFoundError("One or more files have expired. Please upload again.")

    ordered = [by_id[fid] for fid in file_ids]
    for record in ordered:
        if ensure_utc(record.expires_at) <= _now():
            raise ExpiredError("One or more files have expired. Please upload again.")
        if record.job_id is not None:
            raise ValidationError("This file has already been used for a job.")
    return ordered


def create_job(
    db: Session,
    *,
    operation_key: str,
    file_ids: list[uuid.UUID],
    options: dict,
) -> Job:
    operation = operations.get(operation_key)
    if operation is None:
        raise ValidationError("Unknown operation.")
    if not operation.implemented:
        raise ValidationError("This tool is not available yet.")

    if len(file_ids) > settings.max_files_per_job:
        raise ValidationError(
            f"At most {settings.max_files_per_job} files can be processed at once."
        )
    if len(file_ids) > 1 and not operation.multi_file:
        raise ValidationError("This tool works on a single file.")
    if len(file_ids) < operation.min_files:
        raise ValidationError(
            f"{operation.name} needs at least {operation.min_files} files."
        )
    if operation.max_files is not None and len(file_ids) > operation.max_files:
        raise ValidationError(
            f"{operation.name} takes at most {operation.max_files} files."
        )

    files = load_files(db, file_ids)
    if not operation.fits([validation.family_of(r.mime_type) for r in files]):
        raise ValidationError("This tool cannot process this combination of files.")
    for record in files:
        if record.encrypted and not operation.requires_encrypted:
            raise ValidationError("This PDF is password protected. Unlock it first.")
        if operation.requires_encrypted and not record.encrypted:
            raise ValidationError("This PDF is not password protected.")

    # Passwords are validated here so a typo fails fast, then split off: they
    # go to the worker through job_secrets and never into jobs.options.
    options, secret = job_secrets.split(options)
    if operation.key in {"protect", "unlock"}:
        operations.document_password(secret.get("password"))
    elif operation.key == "pipeline":
        if secret:
            raise ValidationError("Put passwords inside the Protect PDF pipeline step.")
        public_steps, step_passwords = operations.pipeline_plan(options.get("steps"))
        options = {"steps": public_steps}
        if step_passwords:
            secret = {"stepPasswords": step_passwords}
    elif secret:
        raise ValidationError("This tool does not take a password.")

    if operation.key == "organize":
        page_count = files[0].page_count
        if page_count is None:
            raise ValidationError("The page count for this PDF is not available.")
        operations.organization_plan(options.get("pages"), page_count)

    expires_at = _now() + timedelta(minutes=settings.file_ttl_minutes)
    job = Job(
        operation=operation.key,
        status=JobStatus.pending,
        progress=0,
        stage="queued",
        options=options,
        input_filename=files[0].original_name,
        expires_at=expires_at,
    )
    db.add(job)
    db.flush()
    job_secrets.stash(job.id, secret)

    for index, record in enumerate(files):
        record.job_id = job.id
        # `files` is already in the caller's order (load_files preserves it).
        # Pinning it here is what makes merge honour the order the user chose,
        # since the worker reads the files back through Job.files.
        record.position = index
        # Inputs live at least as long as the job they belong to.
        record.expires_at = expires_at

    try:
        db.commit()
    except Exception:
        job_secrets.discard(job.id)
        raise
    db.refresh(job)

    events.publish(job.id, events.JOB_CREATED, {"id": str(job.id), "status": "pending"})
    return job


def continue_job(db: Session, job_id: uuid.UUID) -> UploadResponse:
    """Promote a completed PDF result into a new upload so another tool can run on it.

    Copies the processed output into ``uploads`` rather than moving it, so the
    original download link keeps working until its TTL expires and the next job
    can delete its own input copy on completion without breaking the first job.
    """
    job = get_job(db, job_id)

    if job.status == JobStatus.failed:
        raise ConflictError("This job failed, so there is no result to continue with.")
    if job.status != JobStatus.completed or not job.output_stored_name:
        raise ConflictError("This job is still processing.")
    if job.is_expired:
        raise ExpiredError("This result has expired and was deleted.")

    source = storage.open_for_read("processed", job.output_stored_name)
    if source.suffix.lower() != ".pdf":
        raise ValidationError("Only PDF results can be continued in another tool.")

    with source.open("rb") as fh:
        header = fh.read(validation.SNIFF_BYTES)
        try:
            kind = validation.classify(source.name, header, allowed={"pdf"})
        except UnsupportedFileTypeError as exc:
            raise ValidationError(
                "Only PDF results can be continued in another tool."
            ) from exc
        fh.seek(0)
        stored_name, size = storage.save_stream(fh, extension=kind.extension)

    stored_path = storage.resolve("uploads", stored_name)
    try:
        page_count, encrypted = uploads.inspect_stored_file(stored_path, kind)
        record = FileRecord(
            original_name=validation.safe_display_name(
                job.output_filename, fallback=f"pdfflow-{job.operation}.pdf"
            ),
            stored_name=stored_name,
            size=size,
            mime_type=kind.mime_type,
            page_count=page_count,
            encrypted=encrypted,
            expires_at=_now() + timedelta(minutes=settings.file_ttl_minutes),
        )
        db.add(record)
        db.commit()
    except Exception:
        db.rollback()
        storage.delete("uploads", stored_name)
        raise

    db.refresh(record)
    return uploads.build_upload_response([record])


def mark_processing(db: Session, job: Job) -> None:
    job.status = JobStatus.processing
    job.started_at = _now()
    update_progress(db, job, 10, "preparing")


def update_progress(db: Session, job: Job, progress: int, stage: str) -> None:
    job.progress = max(0, min(100, progress))
    job.stage = stage
    db.commit()
    events.publish(
        job.id,
        events.JOB_PROGRESS,
        {
            "id": str(job.id),
            "progress": job.progress,
            "stage": stage,
            "status": job.status.value,
        },
    )


def mark_completed(
    db: Session,
    job: Job,
    *,
    stored_name: str,
    output_filename: str,
    size: int,
    extra: dict | None = None,
) -> None:
    job.status = JobStatus.completed
    job.progress = 100
    job.stage = "completed"
    job.output_stored_name = stored_name
    job.output_filename = validation.safe_display_name(
        output_filename, fallback="result.pdf"
    )
    job.output_size = size
    job.completed_at = _now()
    if extra:
        job.options = {**job.options, "result": extra}
    db.commit()

    events.publish(
        job.id,
        events.JOB_COMPLETED,
        {
            "id": str(job.id),
            "status": "completed",
            "progress": 100,
            "outputFilename": job.output_filename,
            "outputSize": size,
            "downloadUrl": f"/api/download/{job.id}",
            **(extra or {}),
        },
    )


def mark_failed(db: Session, job: Job, message: str) -> None:
    """``message`` must be user-safe — callers translate internal exceptions."""
    job.status = JobStatus.failed
    job.stage = "failed"
    job.error_message = message
    job.completed_at = _now()
    db.commit()
    events.publish(
        job.id,
        events.JOB_FAILED,
        {"id": str(job.id), "status": "failed", "errorMessage": message},
    )
