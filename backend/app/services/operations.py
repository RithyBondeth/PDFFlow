"""The tool catalog.

A single source of truth for which operations exist, what inputs they accept
and which options they take. The API serves this to the frontend so the tool
picker never drifts from what the worker can actually do.

Phase 1 wires the pipeline end-to-end for a starter set of operations; the
remaining entries are advertised as ``implemented=False`` and the UI shows them
as coming soon rather than letting a user queue a job that cannot run.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from app.core.errors import ValidationError

MAX_ORGANIZED_PAGES = 1000
# AES-256 PDF passwords are limited to 127 bytes after UTF-8 encoding.
MAX_PASSWORD_BYTES = 127


@dataclass(frozen=True)
class Operation:
    key: str
    name: str
    description: str
    category: str
    accepts: frozenset[str]
    multi_file: bool = False
    min_files: int = 1
    max_files: int | None = None
    output_extension: str = ".pdf"
    implemented: bool = False
    # True when a single-file tool also accepts multiple files and packs the
    # results into a ZIP archive. File order does not shape batch output.
    batch: bool = False
    # Password-protected PDFs can only go to tools that exist to handle them
    # (Unlock); every other tool needs a document it can read.
    requires_encrypted: bool = False
    # Optional (min, max) number of files per family, for tools whose inputs
    # play different roles: Watermark takes one PDF and at most one image.
    family_limits: dict[str, tuple[int, int]] | None = None
    options_schema: dict = field(default_factory=dict)

    def fits(self, families: list[str]) -> bool:
        """Whether files of these families, in this number, suit the tool."""
        if not set(families) <= self.accepts:
            return False
        if len(families) < self.min_files:
            return False
        if self.max_files is not None and len(families) > self.max_files:
            return False
        if len(families) > 1 and not self.multi_file:
            return False
        if self.family_limits is not None:
            counts = Counter(families)
            for family, (low, high) in self.family_limits.items():
                if not low <= counts[family] <= high:
                    return False
        return True

    def as_dict(self) -> dict:
        return {
            "key": self.key,
            "name": self.name,
            "description": self.description,
            "category": self.category,
            "accepts": sorted(self.accepts),
            "multiFile": self.multi_file,
            "minFiles": self.min_files,
            "maxFiles": self.max_files,
            "outputExtension": self.output_extension,
            "implemented": self.implemented,
            "batch": self.batch,
            "requiresEncrypted": self.requires_encrypted,
            # Whether input order shapes the result (merge, compare, images to PDF).
            # Tools with family limits give each file a role; batch tools run
            # independently per file.
            "ordered": self.multi_file and self.family_limits is None and not self.batch,
            "optionsSchema": self.options_schema,
        }


CATALOG: tuple[Operation, ...] = (
    Operation(
        key="merge",
        name="Merge PDF",
        description="Combine several PDFs into one, in the order you choose.",
        category="organize",
        accepts=frozenset({"pdf"}),
        multi_file=True,
        min_files=2,
        implemented=True,
        # No options: the output order is the order `fileIds` arrives in on
        # /jobs/create, not a separate parameter. An `order` option here would
        # be a second, contradictable source of truth for the same thing.
        options_schema={},
    ),
    Operation(
        key="split",
        name="Split PDF",
        description="Split every page apart, or cut the document by range.",
        category="organize",
        accepts=frozenset({"pdf"}),
        output_extension=".zip",
        implemented=True,
        options_schema={
            "mode": {"type": "string", "enum": ["every_page", "ranges"]},
            "ranges": {"type": "string", "description": "e.g. 1-3,5,8-10"},
        },
    ),
    Operation(
        key="extract_pages",
        name="Extract Pages",
        description="Build a new PDF from the pages you select.",
        category="organize",
        accepts=frozenset({"pdf"}),
        implemented=True,
        options_schema={"pages": {"type": "string", "description": "e.g. 1-3,7"}},
    ),
    Operation(
        key="rotate",
        name="Rotate PDF",
        description="Turn selected pages, or the whole document, by 90/180/270°.",
        category="organize",
        accepts=frozenset({"pdf"}),
        multi_file=True,
        batch=True,
        implemented=True,
        options_schema={
            "angle": {"type": "integer", "enum": [90, 180, 270]},
            "pages": {"type": "string", "description": "Blank means every page."},
        },
    ),
    Operation(
        key="compress",
        name="Compress PDF",
        description="Shrink a PDF while keeping text selectable and readable.",
        category="optimize",
        accepts=frozenset({"pdf"}),
        multi_file=True,
        batch=True,
        implemented=True,
        options_schema={"level": {"type": "string", "enum": ["low", "medium", "high"]}},
    ),
    Operation(
        key="organize",
        name="Organize Pages",
        description="Reorder, delete, rotate and duplicate pages visually.",
        category="organize",
        accepts=frozenset({"pdf"}),
        implemented=True,
        options_schema={
            "pages": {
                "type": "array",
                "minItems": 1,
                "items": {
                    "type": "object",
                    "required": ["source", "rotation"],
                    "properties": {
                        "source": {"type": "integer", "minimum": 1},
                        "rotation": {"type": "integer", "enum": [0, 90, 180, 270]},
                    },
                },
            }
        },
    ),
    Operation(
        key="watermark",
        name="Watermark PDF",
        description="Stamp text or an image across every page.",
        category="edit",
        accepts=frozenset({"pdf", "image"}),
        multi_file=True,
        implemented=True,
        family_limits={"pdf": (1, 1), "image": (0, 1)},
        options_schema={
            "mode": {"type": "string", "enum": ["text", "image"]},
            "text": {"type": "string", "maxLength": 100},
            "color": {"type": "string", "enum": ["gray", "red", "blue", "black"]},
            "size": {"type": "string", "enum": ["small", "medium", "large"]},
            "opacity": {"type": "number", "minimum": 0.05, "maximum": 1},
            "angle": {"type": "integer", "enum": [0, 45]},
            "layout": {"type": "string", "enum": ["center", "tile"]},
            "pages": {"type": "string", "description": "Blank means every page."},
        },
    ),
    Operation(
        key="sign",
        name="Sign PDF",
        description="Draw, type or upload a signature and place it visually on any page.",
        category="edit",
        accepts=frozenset({"pdf"}),
        implemented=True,
        options_schema={
            "page": {"type": "integer", "minimum": 1},
            "x": {"type": "number", "minimum": 0, "maximum": 1},
            "y": {"type": "number", "minimum": 0, "maximum": 1},
            "width": {"type": "number", "minimum": 0.05, "maximum": 0.85},
            "signatureDataUrl": {"type": "string", "description": "Base64 PNG data URL."},
        },
    ),
    Operation(
        key="page_numbers",
        name="Page Numbers",
        description="Stamp page numbers in the header or footer of your document.",
        category="edit",
        accepts=frozenset({"pdf"}),
        multi_file=True,
        batch=True,
        implemented=True,
        options_schema={
            "position": {
                "type": "string",
                "enum": [
                    "bottom_center",
                    "bottom_right",
                    "bottom_left",
                    "top_center",
                    "top_right",
                    "top_left",
                ],
            },
            "format": {
                "type": "string",
                "enum": ["number", "page_of_total", "page_word_of_total"],
            },
            "fontSize": {"type": "integer", "enum": [9, 11, 14]},
            "startAt": {"type": "integer", "minimum": 1, "maximum": 99999},
            "pages": {"type": "string", "description": "Blank means every page."},
        },
    ),
    Operation(
        key="protect",
        name="Protect PDF",
        description="Encrypt with a password and restrict printing or copying.",
        category="security",
        accepts=frozenset({"pdf"}),
        multi_file=True,
        batch=True,
        implemented=True,
        options_schema={
            "password": {
                "type": "string",
                "minLength": 1,
                "description": "Required to open the PDF. Never stored.",
            },
            "allowPrinting": {"type": "boolean", "default": True},
            "allowCopying": {"type": "boolean", "default": True},
        },
    ),
    Operation(
        key="unlock",
        name="Unlock PDF",
        description="Remove protection — the correct password is required.",
        category="security",
        accepts=frozenset({"pdf"}),
        implemented=True,
        requires_encrypted=True,
        options_schema={
            "password": {
                "type": "string",
                "minLength": 1,
                "description": "The document's open or owner password. Never stored.",
            },
        },
    ),
    Operation(
        key="strip_metadata",
        name="Strip Metadata",
        description="Remove author, timestamps, software info and hidden XMP metadata.",
        category="security",
        accepts=frozenset({"pdf"}),
        multi_file=True,
        batch=True,
        implemented=True,
        options_schema={},
    ),
    Operation(
        key="redact",
        name="Redact PDF",
        description=(
            "Permanently destroy sensitive text and regions — not just black boxes."
        ),
        category="security",
        accepts=frozenset({"pdf"}),
        implemented=True,
        options_schema={
            "regions": {"type": "array", "maxItems": 200},
            "patterns": {
                "type": "array",
                "items": {
                    "type": "string",
                    "enum": ["email", "phone", "credit_card", "ssn"],
                },
            },
            "terms": {"type": "array", "maxItems": 20},
            "fillColor": {"type": "string", "enum": ["black", "white"]},
        },
    ),
    Operation(
        key="pipeline",
        name="Pipeline",
        description="Chain multiple PDF tools into a one-click multi-step workflow.",
        category="organize",
        accepts=frozenset({"pdf"}),
        implemented=True,
        options_schema={
            "steps": {
                "type": "array",
                "minItems": 1,
                "maxItems": 6,
                "items": {
                    "type": "object",
                    "required": ["operation"],
                    "properties": {
                        "operation": {
                            "type": "string",
                            "enum": [
                                "strip_metadata",
                                "compress",
                                "rotate",
                                "page_numbers",
                                "watermark",
                                "ocr",
                                "protect",
                            ],
                        },
                        "options": {"type": "object"},
                    },
                },
            }
        },
    ),
    Operation(
        key="ocr",
        name="OCR PDF",
        description="Turn scanned PDFs into searchable, selectable documents.",
        category="convert",
        accepts=frozenset({"pdf"}),
        multi_file=True,
        batch=True,
        implemented=True,
        options_schema={
            "language": {
                "type": "string",
                "enum": ["eng", "fra", "deu", "spa", "khm", "eng+khm"],
            },
            "mode": {"type": "string", "enum": ["skip_text", "force", "redo"]},
            "deskew": {"type": "boolean", "default": True},
        },
    ),
    Operation(
        key="extract_images",
        name="Extract Images",
        description="Pull every embedded image out as PNG or JPEG.",
        category="convert",
        accepts=frozenset({"pdf"}),
        output_extension=".zip",
        implemented=True,
        options_schema={
            "format": {
                "type": "string",
                "enum": ["original", "png"],
                "description": "original keeps JPEGs byte for byte; png converts all.",
            },
            "skipSmall": {"type": "boolean", "default": True},
            "pages": {"type": "string", "description": "Blank means every page."},
        },
    ),
    Operation(
        key="images_to_pdf",
        name="Images to PDF",
        description="Turn JPG, PNG or WEBP images into a single PDF.",
        category="convert",
        accepts=frozenset({"image"}),
        multi_file=True,
        implemented=True,
        # Like merge, page order is the order `fileIds` arrives in.
        options_schema={
            "pageSize": {"type": "string", "enum": ["fit", "a4", "letter"]},
            "margin": {"type": "string", "enum": ["none", "small", "large"]},
        },
    ),
    Operation(
        key="pdf_to_images",
        name="PDF to Images",
        description="Render each page as PNG, JPEG or WEBP.",
        category="convert",
        accepts=frozenset({"pdf"}),
        output_extension=".zip",
        implemented=True,
        options_schema={
            "format": {"type": "string", "enum": ["png", "jpeg", "webp"]},
            "dpi": {"type": "integer", "enum": [72, 150, 300]},
            "pages": {"type": "string", "description": "Blank means every page."},
        },
    ),
    Operation(
        key="office_to_pdf",
        name="Office to PDF",
        description="Convert DOCX, XLSX and PPTX using LibreOffice.",
        category="convert",
        accepts=frozenset({"office"}),
        multi_file=True,
        batch=True,
        implemented=True,
    ),
    Operation(
        key="pdf_to_word",
        name="PDF to Word",
        description="Convert a PDF into an editable Word (.docx) document.",
        category="convert",
        accepts=frozenset({"pdf"}),
        multi_file=True,
        batch=True,
        output_extension=".docx",
        implemented=True,
        options_schema={
            "includeImages": {"type": "boolean", "default": True},
            "pages": {"type": "string", "description": "Blank means every page."},
        },
    ),
    Operation(
        key="pdf_to_text",
        name="PDF to Markdown",
        description="Extract structured Markdown (.md) or plain text (.txt) from a PDF.",
        category="convert",
        accepts=frozenset({"pdf"}),
        multi_file=True,
        batch=True,
        output_extension=".md",
        implemented=True,
        options_schema={
            "format": {"type": "string", "enum": ["markdown", "text"]},
            "includePageBreaks": {"type": "boolean", "default": True},
            "pages": {"type": "string", "description": "Blank means every page."},
        },
    ),
    Operation(
        key="compare",
        name="Compare PDF",
        description=(
            "Highlight text and visual differences between two PDF versions side by side."
        ),
        category="organize",
        accepts=frozenset({"pdf"}),
        multi_file=True,
        min_files=2,
        max_files=2,
        output_extension=".pdf",
        implemented=True,
        options_schema={
            "mode": {"type": "string", "enum": ["both", "text", "visual"]},
        },
    ),
)

BY_KEY: dict[str, Operation] = {op.key: op for op in CATALOG}


def get(key: str) -> Operation | None:
    return BY_KEY.get(key)


def document_password(value: object) -> str:
    """Validate a password option. Runs at the API edge and in the worker."""
    if not isinstance(value, str) or not value:
        raise ValidationError("Enter a password.")
    if len(value.encode("utf-8")) > MAX_PASSWORD_BYTES:
        raise ValidationError("That password is too long.")
    if "\x00" in value:
        raise ValidationError("That password contains an invalid character.")
    return value


def organization_plan(value: object, page_count: int) -> list[dict[str, int]]:
    """Validate and normalize the explicit output plan for Organize Pages.

    This runs before a job is persisted and again in the worker. Keeping the
    nested payload bounded at the API edge prevents a huge page array from
    being stored or queued before the operation gets a chance to reject it.
    """
    if not isinstance(value, list) or not value:
        raise ValidationError("Keep at least one page in the organized PDF.")
    if len(value) > MAX_ORGANIZED_PAGES:
        raise ValidationError(
            f"An organized PDF can contain at most {MAX_ORGANIZED_PAGES} pages."
        )

    plan: list[dict[str, int]] = []
    for item in value:
        if not isinstance(item, dict):
            raise ValidationError("The page arrangement is invalid.")
        source = item.get("source")
        rotation = item.get("rotation", 0)
        if type(source) is not int or not 1 <= source <= page_count:
            raise ValidationError(
                f"A selected page is out of range — this document has {page_count} pages."
            )
        if type(rotation) is not int or rotation not in (0, 90, 180, 270):
            raise ValidationError("Page rotation must be 0, 90, 180 or 270 degrees.")
        plan.append({"source": source, "rotation": rotation})
    return plan


MAX_PIPELINE_STEPS = 6
PIPELINE_STEPS = frozenset(
    {
        "strip_metadata",
        "compress",
        "rotate",
        "page_numbers",
        "watermark",
        "ocr",
        "protect",
    }
)


def pipeline_plan(
    value: object, *, require_protect_password: bool = True
) -> tuple[list[dict], dict[str, str]]:
    """Validate and normalize a multi-step pipeline plan.

    Returns ``(public_steps, step_passwords)`` so passwords on a final
    ``protect`` step can be routed through ``job_secrets`` instead of being
    persisted in ``jobs.options``.
    """
    if not isinstance(value, list) or not value:
        raise ValidationError("Add at least one step to the pipeline.")
    if len(value) > MAX_PIPELINE_STEPS:
        raise ValidationError(
            f"A pipeline can contain at most {MAX_PIPELINE_STEPS} steps."
        )

    public_steps: list[dict] = []
    step_passwords: dict[str, str] = {}
    for index, item in enumerate(value):
        if not isinstance(item, dict):
            raise ValidationError("Each pipeline step must be an object.")
        op_key = item.get("operation")
        if not isinstance(op_key, str) or op_key not in PIPELINE_STEPS:
            raise ValidationError("Unsupported pipeline step.")
        if op_key == "protect" and index != len(value) - 1:
            raise ValidationError("Protect PDF must be the last step in a pipeline.")

        raw_options = item.get("options", {})
        if not isinstance(raw_options, dict) or len(raw_options) > 32:
            raise ValidationError("Invalid options for a pipeline step.")

        public_opts = {k: v for k, v in raw_options.items() if k != "password"}
        has_password = "password" in raw_options
        if op_key == "protect":
            if has_password:
                step_passwords[str(index)] = document_password(
                    raw_options.get("password")
                )
            elif require_protect_password:
                raise ValidationError("Enter a password for the Protect PDF step.")
        elif has_password:
            raise ValidationError("Only Protect PDF takes a password.")

        public_steps.append({"operation": op_key, "options": public_opts})

    return public_steps, step_passwords
