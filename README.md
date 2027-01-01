# OfferLens

OfferLens helps applicants read job and internship offers before signing. It extracts document text, identifies stated employment terms, and surfaces clauses worth discussing with a recruiter. A missing concern does not establish that an offer is safe or that an employer is genuine.

## Features

- Guest analysis of pasted text, PDFs and PNG/JPEG/WebP images. Tesseract handles scan-only pages; users can correct OCR text before analysis.
- Evidence-linked details, compensation, financial obligations, concerns, missing terms and questions for recruiters. A fictional sample report is available without an account.
- Local MiniLM clause topics with deterministic extraction and concern rules. The API falls back to rules when the model is unavailable or busy.
- Company Check using reviewed company details, DNS/MX and public RDAP metadata, with links to official MCA and Udyam checks. It does not decide whether a company is genuine.
- In-memory comparison of up to three offers. Explicit saving, history, export and deletion use optional Supabase Auth and PostgreSQL RLS. Guest analysis remains available without Supabase.

## Architecture

```mermaid
flowchart LR
  Browser[React + Vite app] -->|HTTPS guest requests| API[FastAPI]
  Browser -->|Auth and consented history| DB[Supabase Auth + PostgreSQL RLS]
  API --> Extract[pypdf / PDFium / Tesseract OCR]
  Extract --> Rules[Deterministic extraction + concerns]
  Rules --> NLP[Local MiniLM ONNX classifier]
  API -->|Reviewed metadata only| Public[DNS / public RDAP]
```

The API does not persist uploads or full extracted text. Saving history is explicit and stores selected structured output, with short evidence excerpts only by user choice. Company checks send reviewed domain information to DNS/RDAP services, never the offer letter.

## Stack and structure

| Directory | Purpose |
| --- | --- |
| `frontend/` | React 19, Vite 8, TypeScript, Tailwind CSS 4, Motion, Lucide and React Router |
| `backend/app/api/` | FastAPI health, extraction, analysis and company routes |
| `backend/app/services/` | OCR, deterministic rules, model serving and company metadata |
| `backend/ml/` | Synthetic clause data, scikit-learn training, MiniLM ONNX assets and evaluation tools |
| `backend/tests/` | Document, API, security and analysis regression tests |
| `supabase/` | Versioned Auth/history SQL migration and RLS tests |
| `THIRD_PARTY_LICENSES/` | Model license and dependency notices |

Python runtime: Python 3.13, FastAPI, pypdf, pypdfium2, Pillow, pytesseract, scikit-learn, ONNX Runtime and tokenizers. The independently sourced evaluation clauses and raw example-level reports remain local pending redistribution clearance; Git excludes them. Git also excludes the 90 MB upstream model files. Provision those once with the pinned, hash-checked downloader before building the API image. The small selected classifier artifact remains in the repository.

## Local installation

Install Node.js 22.13+ or 24+, Python 3.13, and Tesseract with English and orientation data. On Windows, set `TESSERACT_CMD` in `backend/.env` if Tesseract is not on `PATH`. From the repository root:

```powershell
cd backend
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m ml.download_model
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

In another terminal:

```powershell
cd frontend
npm ci
Copy-Item .env.example .env
npm run dev
```

Open `http://127.0.0.1:5173`. API health is `http://127.0.0.1:8000/health`, with OpenAPI at `/docs` and `/openapi.json`. Supabase is optional locally. For accounts, set its project URL and **publishable** key in `frontend/.env`, apply the SQL migration, and configure Auth redirects. Never use a service-role key in a `VITE_` variable.

## API

| Method | Path | Input | Result |
| --- | --- | --- | --- |
| GET | `/health` | None | `{ "status": "ok" }` |
| POST | `/api/extract-pdf` | Multipart `file`, PDF up to 5 MiB / 25 pages | Text, page numbers, extraction method and OCR notes |
| POST | `/api/extract-image` | Multipart `file`, PNG/JPEG/WebP up to 5 MiB / 24 MP | Text and OCR notes |
| POST | `/api/analyse-text` | JSON `{ "text": "...", "page_spans": [] }`, up to 100,000 characters | Details, concerns, evidence offsets, topics and comparison terms |
| POST | `/api/company-check` | JSON company name, website, recruiter email and optional IDs | Evidence-based domain and manual-check results |

For example: `curl.exe -X POST http://127.0.0.1:8000/api/analyse-text -H "Content-Type: application/json" -d '{"text":"Monthly stipend: INR 28000."}'`. Extraction and analysis are separate so people can review OCR output. The company endpoint accepts metadata only. Processing overload returns HTTP 503 with `Retry-After`. Guest routes require no token; saved history is accessed directly through Supabase RLS, not FastAPI.

## Actual evaluation

These are **clause-level** results from small project-assembled datasets, not accuracy claims for real offers or fraud detection. The topic model used 321 synthetic training clauses and 87 validation clauses. The selected MiniLM scored macro F1 **0.809** on a 60-clause synthetic test, **0.295** on a frozen 12-clause public-source challenge, and **0.724** on 74 public-source paraphrases. Coverage on the 74-clause set was **75.7%**. The hybrid candidate scored 0.886, 0.426 and 0.743 respectively but exceeded the local 250 ms p95 inference budget. The selected MiniLM's 20-clause batch p95 was 237.7 ms and peak RSS was 281 MiB on the evaluation machine.

On a separate untouched 37-example financial-obligation holdout with 21 annotated concerns, the Phase 5D rules found **14/21**, with **0 false positives**, **7 misses**, precision **1.00**, recall **0.667** and F1 **0.800**. Earlier contextual rules found 8/21. The small public-source sets contain related paraphrases and were not independently double-annotated. OCR errors, unusual contracts, languages other than English and implied terms can reduce performance. No model score establishes employer legitimacy. See the [dataset card](backend/ml/data/README.md) and [capacity measurements](DEPLOYMENT.md#measured-capacity).

Synthetic training can be reproduced from a public clone with `python -m ml.train` in `backend/`. Reproducing independent holdout scores requires separately authorized access to excluded source-derived files. Model assets are fetched only during provisioning; user inference is local.

## Tests

```powershell
cd backend
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
cd ..\frontend
npm test
npm run lint
npm run build
```

Re-run `npm audit` and `python -m pip_audit` before public release. The current advisory review and unverified integrations are in [DEPLOYMENT.md](DEPLOYMENT.md).

## Deployment and licensing

Deploy `frontend/` as a Vercel Vite project: build `npm run build`, output `dist`. `vercel.json` rewrites client routes to `index.html`. Set `VITE_API_BASE_URL` to the public **HTTPS** API origin and, for accounts, `VITE_SUPABASE_URL` and `VITE_SUPABASE_PUBLISHABLE_KEY`. Vite embeds all `VITE_` values in public assets.

Provision the pinned MiniLM assets with `python -m ml.download_model` from `backend/`, then build from the root with `docker build -f backend/Dockerfile -t offerlens-api .`. Set `APP_ENV=production` and `CORS_ORIGINS` to the exact HTTPS frontend origin. Use an HTTPS reverse proxy with body-size and shared rate limits. Configure Supabase production Site URL and allow `/auth/callback` and `/reset-password` on the final frontend origin. Apply the migration and verify RLS with two accounts before enabling saved history. See the [complete release procedure](DEPLOYMENT.md).

The bundled `sentence-transformers/all-MiniLM-L6-v2` model is attributed to Sentence Transformers at pinned revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`; its model card declares Apache-2.0. The [Apache 2.0 text](THIRD_PARTY_LICENSES/Apache-2.0.txt) accompanies redistribution. Runtime dependency licenses and remaining asset-rights checks are in [third-party notices](THIRD_PARTY_LICENSES/NOTICE.md). Public-source paraphrases and raw example-level reports are excluded until their redistribution rights are cleared. The user-provided cinematic image assets need ownership/publication confirmation before a public GitHub release.
