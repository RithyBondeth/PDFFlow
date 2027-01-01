"""Multi-step PDF pipelines: run a sequence of PDF operations in one job.

Each step executes in its own isolated subdirectory and passes its output PDF
directly to the next step. Passwords for a final ``protect`` step arrive via
the read-once secret hand-off (``stepPasswords``) and are never persisted or
returned in result metadata.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from app.core.errors import ValidationError
from app.services.operations import pipeline_plan
from app.worker.operations import OperationContext, OperationResult, get_handler, register
from app.worker.operations.pdf_ops import _stem


@register("pipeline")
def pipeline(ctx: OperationContext) -> OperationResult:
    steps, inline_passwords = pipeline_plan(
        ctx.options.get("steps"), require_protect_password=False
    )
    raw_secret_passwords = ctx.options.get("stepPasswords")
    secret_passwords: dict[str, str] = (
        raw_secret_passwords if isinstance(raw_secret_passwords, dict) else {}
    )
    passwords = {**inline_passwords, **secret_passwords}

    current_input = ctx.inputs[0]
    current_name = ctx.original_names[0]
    previous_dir: Path | None = None
    total = len(steps)

    for index, step in enumerate(steps):
        op_key = str(step["operation"])
        handler = get_handler(op_key)
        if handler is None:
            raise ValidationError(f"Tool '{op_key}' is not available.")

        step_options = dict(step.get("options") or {})
        if op_key == "protect":
            password = passwords.get(str(index))
            if not password:
                raise ValidationError("Enter a password for the Protect PDF step.")
            step_options["password"] = password

        step_dir = ctx.workdir / f"step-{index + 1}"
        step_dir.mkdir(mode=0o700, exist_ok=True)
        step_ctx = OperationContext(
            job_id=ctx.job_id,
            inputs=[current_input],
            original_names=[current_name],
            options=step_options,
            progress=lambda _pct, _stage: None,
            workdir=step_dir,
        )

        result = handler(step_ctx)
        if result.path.suffix.lower() != ".pdf":
            raise ValidationError("Pipeline steps must produce a PDF.")

        # Free the previous intermediate directory once the next step succeeds.
        if previous_dir is not None:
            shutil.rmtree(previous_dir, ignore_errors=True)
        previous_dir = step_dir
        current_input = result.path
        current_name = result.filename

        ctx.progress(30 + int(60 * (index + 1) / total), f"step {index + 1}/{total}")

    final_output = ctx.workdir / "pipeline.pdf"
    shutil.copy2(current_input, final_output)
    if previous_dir is not None:
        shutil.rmtree(previous_dir, ignore_errors=True)

    return OperationResult(
        final_output,
        f"{_stem(ctx.original_names[0])}-pipeline.pdf",
        {
            "stepsRun": [str(step["operation"]) for step in steps],
            "stepCount": total,
        },
    )
