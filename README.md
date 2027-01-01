<div align="center">

<img src="frontend/public/favicon.svg" width="72" height="72" alt="PDFFlow logo">

# PDFFlow

**Fast, private PDF tools that forget you were here. Merge, split, compress, organize and convert documents with no account, no tracking, and no permanent storage.**

[![CI](https://github.com/RithyBondeth/PDFFlow/actions/workflows/ci.yml/badge.svg)](https://github.com/RithyBondeth/PDFFlow/actions/workflows/ci.yml)

![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![Celery](https://img.shields.io/badge/Celery-37814A?style=for-the-badge&logo=celery&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)
![Redis](https://img.shields.io/badge/Redis-DC382D?style=for-the-badge&logo=redis&logoColor=white)
![Nuxt](https://img.shields.io/badge/Nuxt-00DC82?style=for-the-badge&logo=nuxtdotjs&logoColor=white)
![Vue.js](https://img.shields.io/badge/Vue.js-4FC08D?style=for-the-badge&logo=vuedotjs&logoColor=white)
![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS-06B6D4?style=for-the-badge&logo=tailwindcss&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-2496ED?style=for-the-badge&logo=docker&logoColor=white)

</div>

<!-- product-images:start -->

## Product preview

<p align="center">
  <img src="docs/product-images/hero.png" alt="PDFFlow — PDF tools without accounts, trackers, or lingering files." width="100%">
</p>

<table>
<tr>
  <td width="33%"><img src="docs/product-images/feature-01.png" alt="The PDF job. Without the account. — Merge, split, compress, convert, protect, and watermark documents." width="100%"></td>
  <td width="33%"><img src="docs/product-images/feature-02.png" alt="Upload. Process. Download. Done. — Inputs are deleted after processing; generated results expire within 30 minutes." width="100%"></td>
  <td width="33%"><img src="docs/product-images/feature-03.png" alt="A useful set of document tools. — Choose a focused tool and take the finished file with you." width="100%"></td>
</tr>
</table>

<!-- product-images:end -->

---

![PDFFlow landing page](docs/images/pdfflow-landing.png)

## Overview

Most online document tools ask for an account, track how you use them, or leave you wondering where your files went. PDFFlow keeps a simpler promise: **upload a document, do the job, download the result, and leave no footprint.**

There are no accounts, session cookies, analytics, or advertising trackers. Uploaded files are stored under generated names in temporary storage. Inputs are deleted as soon as processing ends, and results expire within 30 minutes.

## Features

| Tool               | What it does                                                              | Output |
| ------------------ | ------------------------------------------------------------------------- | ------ |
| **Merge PDF**      | Combine multiple PDFs in drag-and-drop order                              | PDF    |
| **Split PDF**      | Split every page, or use explicit page ranges                             | ZIP    |
| **Extract Pages**  | Build a new document from selected pages                                  | PDF    |
| **Rotate PDF**     | Rotate the whole document or selected pages                               | PDF    |
| **Organize Pages** | Reorder, rotate, duplicate and remove pages visually                      | PDF    |
| **Compress PDF**   | Choose a compression level and compare file sizes                         | PDF    |
| **Office to PDF**   | Convert DOCX, XLSX and PPTX with LibreOffice                              | PDF / ZIP  |
| **PDF to Word**     | Convert a PDF into an editable Word (.docx) document                      | DOCX / ZIP |
| **PDF to Markdown** | Extract structured Markdown (.md) or plain text (.txt) for notes & LLMs   | MD / ZIP   |
| **Compare PDF**     | Highlight text and visual differences between two PDFs side by side       | PDF        |
| **Images to PDF**   | Turn JPG, PNG and WEBP images into one PDF                                | PDF        |
| **PDF to Images**  | Render pages as PNG, JPEG or WEBP at 72, 150 or 300 DPI                   | ZIP    |
| **Protect PDF**    | Encrypt with AES-256 and optionally restrict printing or copying          | PDF / ZIP |
| **Unlock PDF**     | Remove protection with the document's password                            | PDF       |
| **Strip Metadata** | Remove author, timestamps, software info and hidden XMP metadata          | PDF / ZIP |
| **Redact PDF**     | Permanently destroy sensitive text, PII patterns, and drawn regions       | PDF       |
| **Pipeline**       | Run one-click multi-step recipes or custom workflows in a single job      | PDF       |
| **Watermark PDF**  | Stamp text or a logo, centered or tiled, with a live preview              | PDF       |
| **Sign PDF**       | Draw, type or upload a signature and place it visually on any page        | PDF       |
| **Page Numbers**   | Stamp page numbers in the header or footer with custom format and ranges  | PDF / ZIP |
| **OCR PDF**        | Turn scanned PDFs into searchable, selectable documents with OCRmyPDF     | PDF / ZIP |
| **Extract Images** | Pull out every embedded image, with JPEGs untouched and transparency kept | ZIP       |

Also included:

- **Operation chaining:** continue directly from any completed PDF into the next tool without downloading and re-uploading.
- **Batch mode:** drop multiple files into Compress, Rotate, Protect, Strip Metadata, Page Numbers, OCR, or Office to PDF to get a single ZIP.
- **Live progress** over Server-Sent Events.
- **A public REST API,** with no keys or accounts needed.
- **Responsive UI** with light and dark themes.
- **Uploads treated as hostile:** content signatures, extensions and size limits are checked while the file streams in.
- **Rate limiting** and safe error envelopes that include request IDs.

## Tech Stack

| Area            | Technology                                                |
| --------------- | --------------------------------------------------------- |
| Frontend        | Nuxt 4, Vue 3, TypeScript, Tailwind CSS 4, Nuxt UI, Pinia |
| API             | FastAPI, Pydantic v2, SQLAlchemy 2, Alembic               |
| Processing      | Celery 5, PyMuPDF, pypdf, Pillow, LibreOffice             |
| Data and events | PostgreSQL 16, Redis 7                                    |
| Infrastructure  | Docker Compose, Nginx, Railway                            |
| Testing         | Pytest, Vitest, GitHub Actions                            |

## Architecture

```text
┌──────────────┐       ┌──────────────┐       ┌──────────────┐
│ User browser │──────►│    Nginx     │──────►│    Nuxt 4    │
└──────────────┘ HTTPS │ rate limiting│       │   frontend   │
                       └──────┬───────┘       └──────────────┘
                              │ /api
                       ┌──────▼───────┐
                       │   FastAPI    │
                       └───┬──────┬───┘
                           │      │
                  ┌────────▼─┐  ┌─▼──────────┐
                  │PostgreSQL│  │   Redis    │
                  │ metadata │  │queue+pubsub│
                  └──────────┘  └─────┬──────┘
                                      │
                                ┌─────▼──────┐
                                │   Celery   │
                                │   worker   │
                                └─────┬──────┘
                                      │
                                ┌─────▼──────┐
                                │ temporary  │
                                │  storage   │
                                └────────────┘
```

Redis is both the Celery broker and the pub/sub channel for live progress, so API replicas can scale horizontally. See [architecture.md](docs/architecture.md) and the [security model](docs/security.md).

## Getting Started

### Prerequisites

- [Docker](https://docs.docker.com/get-docker/) with Compose

### Installation

**Build locally:**

```bash
git clone https://github.com/RithyBondeth/PDFFlow.git
cd PDFFlow
cp .env.example .env
docker compose up --build
```

**Or pull prebuilt multi-arch images from GHCR (no local build):**

```bash
git clone https://github.com/RithyBondeth/PDFFlow.git
cd PDFFlow
cp .env.example .env
docker compose --env-file .env \
  -f infrastructure/docker-compose.yml \
  -f infrastructure/docker-compose.prebuilt.yml up -d
```

Set `PDFFLOW_IMAGE_TAG` in `.env` to pin a specific release tag (defaults to `latest`).

Open [http://localhost:8080](http://localhost:8080). Interactive API docs are at [http://localhost:8080/docs](http://localhost:8080/docs).

<details>
<summary><strong>Run the services separately for development</strong></summary>

```bash
# Backend
cd backend
python -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/uvicorn app.main:app --reload

# Worker and scheduler (Redis and PostgreSQL must be running)
.venv/bin/celery -A app.worker.celery_app.celery_app worker --loglevel=info
.venv/bin/celery -A app.worker.celery_app.celery_app beat --loglevel=info

# Frontend
cd frontend
npm install
npm run dev
```

</details>

### Environment Variables

| Variable                   | Default          | Purpose                                   |
| -------------------------- | ---------------- | ----------------------------------------- |
| `HTTP_PORT`                | `8080`           | Public Nginx port                         |
| `MAX_UPLOAD_BYTES`         | `104857600`      | Per-file upload limit (100 MB)            |
| `MAX_FILES_PER_JOB`        | `25`             | Files accepted by one job                 |
| `FILE_TTL_MINUTES`         | `30`             | Maximum result lifetime                   |
| `CLEANUP_INTERVAL_SECONDS` | `300`            | Expired-file sweep interval               |
| `CORS_ORIGINS`             | Localhost        | Allowed browser origins                   |
| `TRUSTED_PROXIES`          | Private networks | Proxies allowed to set forwarding headers |

### Testing

```bash
cd backend && .venv/bin/pytest
cd frontend && npm test && npm run typecheck && npm run build
```

## API

| Method | Endpoint                | Purpose                                                  |
| ------ | ----------------------- | -------------------------------------------------------- |
| `GET`  | `/api/operations`       | Discover the available tools and their file requirements |
| `POST` | `/api/upload`           | Upload one or more validated files                       |
| `POST` | `/api/jobs/create`      | Queue an operation                                       |
| `GET`  | `/api/jobs/{id}/events` | Follow progress over Server-Sent Events                  |
| `GET`  | `/api/jobs/{id}/status`   | Poll the job status                                      |
| `GET`  | `/api/download/{id}`      | Download the completed result                            |
| `POST` | `/api/jobs/{id}/continue` | Promote a completed PDF result into a new upload         |
| `GET`  | `/api/health`             | Check API, PostgreSQL and Redis health                   |

Swagger UI is at `/docs`, ReDoc at `/redoc`, and the OpenAPI schema at `/openapi.json`.

## Project Structure

```text
PDFFlow/
├── frontend/                  # Nuxt application and server proxy
├── backend/
│   ├── app/api/routes/        # Health, uploads, jobs, downloads
│   ├── app/services/          # Validation, storage, events, rate limiting
│   ├── app/worker/            # Celery tasks and document operations
│   └── tests/
├── database/migrations/       # Alembic migrations
├── infrastructure/            # Production Compose and Nginx configuration
├── docs/                      # Architecture, security, deployment guides
└── compose.yaml               # Local full-stack entry point
```

## Deployment

- **Railway:** follow the [Railway deployment guide](docs/railway.md).
- **Docker host:** combine the development and production Compose files, as described in [`infrastructure/docker-compose.prod.yml`](infrastructure/docker-compose.prod.yml).
- **TLS:** the production Nginx configuration supports Let's Encrypt through the included Certbot services.

In production, set a strong PostgreSQL password, use the exact public origin for CORS, narrow the trusted proxy ranges, and run **exactly one** Celery beat replica.

## Contributing

Contributions, bug reports, and feature ideas are welcome. Fork the repository, create a focused branch, add tests, and open a pull request. For larger changes, [open an issue](https://github.com/RithyBondeth/PDFFlow/issues/new) first.

If PDFFlow is useful to you, please [⭐ star the repository](https://github.com/RithyBondeth/PDFFlow).

## Author

**Rithy Bondeth** — Full Stack Developer & AI Engineer

[![Portfolio](https://img.shields.io/badge/Portfolio-0A0A0A?style=for-the-badge&logo=vercel&logoColor=white)](https://bondeth.dev)
[![GitHub](https://img.shields.io/badge/GitHub-181717?style=for-the-badge&logo=github&logoColor=white)](https://github.com/RithyBondeth)
[![LinkedIn](https://img.shields.io/badge/LinkedIn-0A66C2?style=for-the-badge&logo=linkedin&logoColor=white)](https://www.linkedin.com/in/rithy-bondeth-484073282/)

## License

Distributed under the MIT License. See [`LICENSE`](LICENSE) for details.
