"""Optical Character Recognition (OCR) through an isolated OCRmyPDF process.

Turns scanned or image-only PDFs into searchable, selectable PDFs while keeping
the original page appearance intact. Only server-generated paths and allow-listed
language codes ever reach the subprocess, with ``shell=False``.
"""

from __future__ import annotations

import os
import shutil
import subprocess

from app.core.errors import ValidationError
from app.worker.operations import OperationContext, OperationResult, register
from app.worker.operations.batch import run_batch
from app.worker.operations.pdf_ops import _open, _stem

OCR_TIMEOUT_SECONDS = 300

LANGUAGES = (
    "eng",
    "fra",
    "deu",
    "spa",
    "khm",
    "eng+khm",
)
MODES = ("skip_text", "force", "redo")


def _choice(options: dict, key: str, allowed, default):
    value = options.get(key, default)
    if value not in allowed:
        raise ValidationError(f"Unsupported OCR {key}.")
    return value


def _deskew(options: dict) -> bool:
    value = options.get("deskew", True)
    if not isinstance(value, bool):
        raise ValidationError("Deskew option must be true or false.")
    return value


def _ocr_one(ctx: OperationContext) -> OperationResult:
    language = _choice(ctx.options, "language", LANGUAGES, "eng")
    mode = _choice(ctx.options, "mode", MODES, "skip_text")
    deskew = _deskew(ctx.options)

    source = ctx.inputs[0]
    # Validate readability and reject encrypted PDFs before spawning OCRmyPDF.
    _open(source)

    ocrmypdf = shutil.which("ocrmypdf")
    if ocrmypdf is None:
        raise RuntimeError("OCRmyPDF is not installed in the worker image")

    output = ctx.workdir / "ocr.pdf"
    temporary = ctx.workdir / "ocr-tmp"
    temporary.mkdir(mode=0o700, exist_ok=True)

    command = [
        ocrmypdf,
        "--language",
        language,
        "--jobs",
        "2",
        "--optimize",
        "1",
        "--output-type",
        "pdf",
    ]
    if mode == "skip_text":
        command.append("--skip-text")
    elif mode == "force":
        command.append("--force-ocr")
    else:
        command.append("--redo-ocr")
    if deskew:
        command.append("--deskew")
    command.extend([str(source), str(output)])

    environment = {
        "HOME": str(temporary),
        "LANG": "C.UTF-8",
        "PATH": os.environ.get("PATH", os.defpath),
        "TMPDIR": str(temporary),
    }

    ctx.progress(45, "ocr")
    try:
        completed = subprocess.run(  # noqa: S603 - fixed executable, shell disabled
            command,
            cwd=ctx.workdir,
            env=environment,
            capture_output=True,
            check=False,
            timeout=OCR_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired as exc:
        raise ValidationError(
            "This PDF took too long to OCR. Try a smaller file or fewer pages."
        ) from exc

    if completed.returncode != 0 or not output.is_file():
        raise ValidationError("OCR could not process this PDF.")
    try:
        with output.open("rb") as fh:
            is_pdf = output.stat().st_size > 5 and fh.read(5) == b"%PDF-"
    except OSError as exc:
        raise ValidationError("OCR could not process this PDF.") from exc
    if not is_pdf:
        output.unlink(missing_ok=True)
        raise ValidationError("OCR could not process this PDF.")

    ctx.progress(90, "finishing")
    return OperationResult(
        output,
        f"{_stem(ctx.original_names[0])}-ocr.pdf",
        {"language": language, "mode": mode, "deskew": deskew},
    )


@register("ocr")
def ocr(ctx: OperationContext) -> OperationResult:
    return run_batch(ctx, _ocr_one, zip_stem="ocr-pdfs", stage="ocr")
