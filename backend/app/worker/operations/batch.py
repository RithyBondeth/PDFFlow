"""Batch runner for operations that process one file at a time.

When one input arrives, the single-file handler runs directly and returns its
normal ``.pdf`` output. When multiple inputs arrive, each file runs in its own
isolated subdirectory and all outputs are packed into a single ``.zip`` with
deduplicated archive names, freeing each intermediate directory as soon as it
is archived so tmpfs RAM usage stays bounded.
"""

from __future__ import annotations

import shutil
import zipfile
from collections.abc import Callable
from pathlib import Path

from app.worker.operations import OperationContext, OperationResult


def _unique_arcname(name: str, seen: set[str]) -> str:
    candidate = name
    stem = Path(name).stem or "document"
    suffix = Path(name).suffix
    counter = 2
    while candidate.lower() in seen:
        candidate = f"{stem}-{counter}{suffix}"
        counter += 1
    seen.add(candidate.lower())
    return candidate


def run_batch(
    ctx: OperationContext,
    single: Callable[[OperationContext], OperationResult],
    *,
    zip_stem: str,
    stage: str = "processing",
) -> OperationResult:
    if len(ctx.inputs) == 1:
        return single(ctx)

    archive_path = ctx.workdir / f"{zip_stem}.zip"
    seen: set[str] = set()
    total = len(ctx.inputs)

    with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for index, (path, original_name) in enumerate(
            zip(ctx.inputs, ctx.original_names, strict=True), start=1
        ):
            item_dir = ctx.workdir / f"item-{index}"
            item_dir.mkdir(mode=0o700, exist_ok=True)
            item_ctx = OperationContext(
                job_id=ctx.job_id,
                inputs=[path],
                original_names=[original_name],
                options=ctx.options,
                progress=lambda _pct, _stage: None,
                workdir=item_dir,
            )
            try:
                item_result = single(item_ctx)
                arcname = _unique_arcname(item_result.filename, seen)
                archive.write(item_result.path, arcname=arcname)
            finally:
                shutil.rmtree(item_dir, ignore_errors=True)
            ctx.progress(30 + int(60 * index / total), stage)

    return OperationResult(
        archive_path,
        f"{zip_stem}.zip",
        {"fileCount": total, "batch": True},
    )
