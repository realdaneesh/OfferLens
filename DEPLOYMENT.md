# OfferLens deployment preparation

OfferLens is an account-free utility. It needs a static frontend and one FastAPI service. No database, Supabase project, authentication redirect, paid API or external inference service is required. Nothing in this repository has been publicly deployed or pushed.

## Frontend on Vercel

Set the project root to `frontend`, framework to Vite, build command to `npm run build`, and output directory to `dist`. The checked-in `frontend/vercel.json` rewrites SPA routes to `index.html` following [Vercel's Vite guidance](https://vercel.com/docs/frameworks/frontend/vite). Set the public build-time variable `VITE_API_BASE_URL=https://YOUR_API_DOMAIN` with no path. Rebuild after changing it. The production client rejects an HTTP API URL and does not fall back to localhost.

Serve the frontend over HTTPS. Check hard reloads on `/analyse`, `/company-check`, `/compare` and `/sample-report`. Old `/login`, `/signup`, `/recover`, `/reset-password`, `/auth/callback` and `/dashboard` paths now show the ordinary 404 page. Do not configure Auth or Supabase variables. Avoid caching `index.html` beyond a deployment; fingerprinted Vite assets can be cached normally.

## Docker API

Provision the pinned, SHA-256-checked MiniLM assets from `backend/` before building. The 90 MB ONNX model is excluded from Git; the image copies the local assets and the small selected classifier artifact. Build from the repository root:

```powershell
cd backend
.\.venv\Scripts\python.exe -m ml.download_model
cd ..
Copy-Item backend/.env.production.example backend/.env.production.local
# Edit CORS_ORIGINS in backend/.env.production.local to the exact HTTPS frontend origin.
docker build -f backend/Dockerfile -t offerlens-api:local .
docker run --rm --name offerlens-api --read-only --tmpfs /tmp:rw,nosuid,size=512m `
  --cpus=2 --memory=1g --pids-limit=128 --security-opt no-new-privileges `
  --env-file backend/.env.production.local -p 127.0.0.1:8000:8000 offerlens-api:local
```

Check `http://127.0.0.1:8000/health` and `docker inspect --format '{{.State.Health.Status}}' offerlens-api`. The Dockerfile installs Tesseract English and orientation data, loads the local classifier at build time, runs as UID 10001, disables Uvicorn access logs, and uses one worker so the model loads once. Runtime requests do not download model assets. The image includes third-party model license notices.

For production, create an untracked env file based on `backend/.env.production.example`. Set `APP_ENV=production` and `CORS_ORIGINS=["https://YOUR_FRONTEND_DOMAIN"]` using exact origins. Production startup rejects HTTP CORS origins. Expose the API only through a trusted HTTPS reverse proxy; bind the container to a private interface, limit request bodies to at most 6 MiB, disable request/response body logging, and set shared edge rate limits. Enable HSTS after HTTPS works. The container ignores forwarded headers by default, so its per-peer limiter sees the proxy; configure an exact trusted proxy address before relying on forwarded client IPs. Do not trust arbitrary `X-Forwarded-For` headers.

## Processing and privacy

The API allows a 5 MiB upload, 25 PDF pages, 24 MP images and 100,000 text characters. OCR is limited to 12 seconds per page and 60 seconds per document; extraction and analysis use bounded worker pools and return HTTP 503 with `Retry-After` when full. Rate limits are per worker, so public ingress needs shared limits. A native PDF operation stuck inside a thread cannot be forcibly killed by an HTTP timeout; use a worker supervisor and consider process isolation for hostile files.

The browser holds current results only in React memory. Reloading or closing the tab clears them. Explicit JSON export writes a file to the user's device and excludes full uploaded documents and extracted text; supporting excerpts are included only when the user selects the option. FastAPI does not persist uploads or document text. Tesseract uses temporary files during OCR; a process crash may leave them on a normal disk, so the container uses a nonpersistent `/tmp` tmpfs. Company Check sends reviewed domain names to DNS and fixed public RDAP hosts, never offer text, and does not follow URL redirects from a document.

## ARM64 readiness

A dry-run binary wheel resolution for Python 3.13 against Linux `manylinux_2_28_aarch64` and `manylinux2014_aarch64` succeeded for the pinned `backend/requirements.txt`, including ONNX Runtime, scikit-learn, tokenizers, PDFium and Pillow. The official Python 3.13 slim Bookworm base and Debian Tesseract packages have ARM64 variants. This establishes package availability, **not** a working Ampere deployment. The ONNX graph/tokenizer are platform neutral; native wheels and OCR libraries are architecture specific.

On an ARM64 host, build with `docker build --platform linux/arm64 -f backend/Dockerfile -t offerlens-api:arm64 .`. Start with read-only root and tmpfs as above. Verify the container health status, `tesseract --list-langs`, scanned and native PDF extraction, and a text response with `classification_status=model`. Measure image size, startup, model/OCR latency and peak memory on that host. An emulated build is not a substitute for native testing.

## Measured local capacity

### Phase 10C release probe (native Windows, 1 January 2027)

The original Phase 10C generated-document checks and 32-request text batches are recorded in [phase10c-local.json](backend/benchmarks/phase10c-local.json). This ran a fresh production-configured Uvicorn worker on Windows 11 with 12 logical CPUs, **not** in Docker. Startup to healthy response was **5.63 s**; warm worker RSS was **307.16 MiB**. A generated text PDF extracted successfully and the local MiniLM classified its text (`classification_status=model`, 20.99 ms reported inference). Windows Tesseract is absent: both scanned PDF and PNG OCR returned the expected `503 ocr_unavailable`, so actual OCR time and memory were **not measured in Phase 10C**.

| Clients | Success / 32 | Model responses | Rules fallbacks | Success req/s | Mean / p95 response ms | CPU cores used | Peak RSS MiB |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 32 | 32 | 0 | 5.54 | 180 / 193 | 0.99 | 313.37 |
| 2 | 32 | 32 | 0 | 8.97 | 221 / 257 | 2.00 | 315.50 |
| 4 | 32 | 32 | 0 | 9.07 | 420 / 506 | 2.09 | 316.81 |
| 8 | 32 | 31 | 1 `model_busy` | 9.22 | 767 / 910 | 2.03 | 316.98 |
| 16 | 8; 24 HTTP 503 | 7 | 1 `model_busy` | 8.68 | 165 / 712 | 2.09 | 317.99 |

At 16 clients, fast overload responses lower the overall mean; model-serving responses had 854 ms p95. The same probe confirmed `413` for excessive text and a >5 MiB PDF, `422` for malformed PDF, exact-origin CORS, `Cache-Control: no-store`, and [200, 200, 200, 429] with `Retry-After: 60` under a three-analysis-per-minute setting. The synthetic private sentinel was absent from API responses and captured worker logs. Backend tests cover sanitized `504` timeout response paths; a deliberately stalled PDF/OCR operation was not live-timed here. CPU is process CPU time divided by elapsed time, and RSS is sampled worker memory; image size and container resource use remain unmeasured. This benchmark is a different run from Phase 9, so its numbers are not a controlled before/after comparison.

### Phase 10D native Linux verification (1 January 2027)

The archived Phase 10C commit `b286f58` was tested on a native x86_64 Linux worker with Python 3.12.16, the pinned direct backend dependencies, and Tesseract 5.5.0 (`eng` and `osd` installed). All three official MiniLM assets were provisioned by `ml.download_model` and verified against the pinned SHA-256 hashes. This is **not** the Python 3.13 Docker image or a native ARM64 host.

From `backend/`, with the dependencies and assets installed:

```bash
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_THREAD_LIMIT=1 TOKENIZERS_PARALLELISM=false python -m scripts.release_probe --require-ocr --output benchmarks/phase10d-native-linux.json
```

The probe now honors `--require-ocr` for local runs, checks the expected synthetic company name in the OCR result when required, records end-to-end OCR latency, and saves JSON for both local and external runs only when `--output` is given. This prevents overwriting the historical Windows benchmark and removes the incorrect Windows-only label for native runs.

Measured results: [phase10d-native-linux.json](backend/benchmarks/phase10d-native-linux.json).

| Check | Result |
| --- | --- |
| Backend unit/integration tests | 71 passed, none skipped |
| Actual Tesseract image, scanned PDF and mixed-PDF integration | Passed; corrected OCR text was analysable |
| Native PDF and MiniLM inference | HTTP 200, model classification; 20.104 ms reported inference on fixture |
| Scanned PDF OCR | HTTP 200, 2.696 s end-to-end |
| PNG OCR | HTTP 200, 1.262 s end-to-end |
| Startup / ready worker RSS | 5.248 s / 406.72 MiB |
| Peak sampled worker RSS during text load | 423.47 MiB (not OCR process-tree or container memory) |
| Limits, malformed PDF, CORS, no-store, log sentinel | Passed |
| Rate limit | 200, 200, 200, 429; Retry-After 60 |
| Frontend tests / lint / production build | 6 passed / passed / passed |
| Dependency audit | npm: 0 advisories; installed Python environment: 1 Pillow advisory, no fix listed |

| Text clients | Success / 32 | Model responses | Successful requests/s | Response p95 ms |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 32 | 32 | 4.57 | 361 |
| 2 | 32 | 32 | 7.57 | 492 |
| 4 | 32 | 31 | 6.60 | 769 |
| 8 | 32 | 30 | 6.63 | 1390 |
| 16 | 8 | 7 | 8.71 | 734 |

At 16 clients, the other 24 requests returned HTTP 503; fast rejected requests lower aggregate latency (model-serving p95 was 848 ms). These native Linux timings are not a controlled comparison with Windows, nor a capacity guarantee. No fresh browser regression, live deliberately stalled OCR/PDF timeout, Docker resource measurement or ARM64 run was performed in Phase 10D.

**Pillow release blocker:** Pillow 13.0.0 is still the newest version obtainable from the checked package index. The installed package audit reported CVE-2026-137940 with no fixed version. Regression tests now verify that a TIFF disguised as PNG is rejected before OCR and a valid 16-bit PNG is normalized into grayscale for OCR. These tests confirm the existing mitigation boundary, not a patched Pillow installation. Do not claim the dependency vulnerability is resolved. Upgrade and re-run audits and regression tests when a fixed and installable release is available; otherwise explicitly review and document the release-risk decision before public deployment.

Docker CLI/daemon and Podman were not present in the Phase 10D Linux environment. Container image validation remains pending, along with licensing decisions, live public HTTPS/ingress verification and native ARM64 measurements. No deployment or paid resources were created.

### Container verification when a Docker daemon is available

Docker CLI is installed in this workspace, but Docker Desktop did not provide a daemon and WSL is absent. Consequently the image has **not** been built or started here. On Windows, first install/enable a supported Docker Desktop Linux-container backend and confirm `docker info` succeeds. From the repository root, with the model assets provisioned, copy `backend/.env.production.example` to ignored `backend/.env.production.local` and edit its exact HTTPS frontend origin:

```powershell
docker build -f backend/Dockerfile -t offerlens-api:10c .
docker run --rm --name offerlens-api --read-only --tmpfs /tmp:rw,nosuid,size=512m `
  --cpus=2 --memory=1g --pids-limit=128 --security-opt no-new-privileges `
  --env-file backend/.env.production.local -e API_ANALYSIS_PER_MINUTE=10000 `
  -e API_UPLOAD_PER_MINUTE=10000 -e API_GLOBAL_PER_MINUTE=10000 `
  -p 127.0.0.1:8000:8000 offerlens-api:10c
```

In another terminal, run these checks from the repository root (substitute the actual allowed HTTPS origin):

```powershell
docker inspect --format '{{.State.Health.Status}}' offerlens-api
docker exec offerlens-api tesseract --list-langs
docker exec offerlens-api python -c "from pathlib import Path; from app.services.classifier import load_classifier; assert load_classifier(Path('/app/ml/artifacts/selected.joblib'), Path('/app/ml/assets/minilm'))"
cd backend
.\.venv\Scripts\python.exe -m scripts.release_probe --url http://127.0.0.1:8000 --origin https://offerlens.example --require-ocr --benchmark
cd ..
docker stats --no-stream offerlens-api
docker inspect --format '{{.State.StartedAt}} {{.State.Health.Status}} {{.SizeRw}}' --size offerlens-api
```

The external probe asserts native PDF, scanned PDF and image OCR, model inference, bounds, CORS and no-store headers, then measures text throughput/latency/fallbacks at 1/2/4/8/16 clients. It cannot see container CPU/RAM; record `docker stats` during the batches and measure startup from container start to first healthy response. Repeat with ordinary production rate limits to verify `429`; repeat with a tighter `--cpus`/queue setting to check `503` overload, and record OCR timing with several generated scans. Inspect `docker logs` for document text and scan the built image/dependencies. Reset rate limits before opening public traffic. These steps are instructions for a future runtime, **not claimed results**.

### Local production frontend integration

`cd frontend; npm run smoke:production` built the actual Vite production bundle with an HTTPS API URL, served it through a temporary self-signed HTTPS proxy and started the backend in `APP_ENV=production` with an exact HTTPS CORS origin. Headless Chrome completed desktop and mobile landing, analysis, comparison, Company Check, export, route and console checks. Screenshots are under ignored `screenshots/phase10c-production/`. The certificate exception is confined to this local browser test; public TLS, Vercel hosting and an actual Docker backend were not exercised.

### Prior Phase 9 capacity data

The [Phase 9 benchmark data](backend/benchmarks/phase9.json) came from one local Windows 11 Uvicorn worker with an Intel CPU exposing 12 logical processors. Each text level sent 32 requests containing the same 20 synthetic clauses. Rates count successful responses. The baseline at four or more clients appears faster because most requests fell back to rules.

| Text clients | Before model responses | Before successful req/s | After model responses | After success/failure | After successful req/s | After avg/p95 ms |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 32/32 | 3.91 | 32/32 | 32/0 | 3.83 | 261/370 |
| 2 | 32/32 | 6.43 | 32/32 | 32/0 | 6.74 | 294/401 |
| 4 | 4/32 | 50.66 | 32/32 | 32/0 | 6.83 | 555/681 |
| 8 | 4/32 | 50.04 | 30/32 | 32/0 | 6.87 | 1052/1522 |
| 16 | 4/32 | 44.07 | 8/32 | 8/24 HTTP 503 | 6.89 | 205/964 |

At 16 clients, fast 503 responses lower the overall mean. The optimized worker used about 292 MiB ready RSS and 308 MiB sampled peak for text load. Model inference means ranged from 242 to 302 ms by level. The OCR test on the same synthetic scanned PDF reached 4/16 successes at 16 clients, 0.74 successful req/s, 5299 ms response p95, and about 556 MiB peak process-tree memory. Mean OCR time was 2385 ms. No pre-change OCR measurements were captured. The model assets occupy 86.7 MiB on disk. For this tested one-worker load, **2 vCPU and 1 GiB RAM** is a starting estimate that still needs real-document and ARM64 validation; 2 GiB/4 vCPU for two workers is provisional, not a measured result. Reserve at least 2 GiB image storage until the Linux image is measured.

## Security and publication status

The backend accepts exact HTTP(S) CORS origins only and requires HTTPS origins in production. Company Check validates public domains, uses bounded DNS/RDAP requests, and prevents private-address and redirect-based SSRF paths. API errors do not echo document contents. The archive branch `archive/supabase-phase10a` preserves the former account implementation locally; the active branch has no Supabase dependency, SQL migration or account route.

Both the Phase 10C re-audit and Phase 10D installed-environment audit found **zero npm advisories** and one Pillow 13.0.0 advisory, [CVE-2026-137940](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9). The advisory database reported no available fix; [Pillow upstream](https://github.com/python-pillow/Pillow/security/advisories/GHSA-rr9w-vmjp-9cg9) names 13.1.0 as patched, but that release was not available in the checked package index on 1 January 2027. Its reported trigger involves TIFF mode-I and ImageMath; OfferLens accepts PNG/JPEG/WebP and does not call ImageMath. Recheck and update Pillow when a fixed release is available. Source-derived evaluation paraphrases and raw example-level reports remain excluded from Git pending redistribution review. The supplied cinematic PNG assets need ownership/publication confirmation. A public source-code license has not been selected.

## Release smoke checklist

1. Run `python -m unittest discover -s tests -v` and `python -m scripts.release_probe` from `backend/`, then `npm test`, `npm run lint`, `npm run build`, `npm run smoke:browser`, and `npm run smoke:production` from `frontend/`. The browser scripts need Chrome on Windows; the production smoke script also needs Git OpenSSL and writes ignored screenshots to `screenshots/phase10c-production/`. Re-run `npm audit`, `python -m pip_audit -r requirements.txt`, and scan the built Linux image.
2. On the actual ARM64 host, confirm non-root UID, `/health`, model startup, Tesseract languages, OCR, deterministic fallback with `ML_ENABLED=false`, and memory limits.
3. Through HTTPS, test PDF and image upload, OCR correction, evidence highlighting, Company Check, comparison of three offers, and JSON exports with and without evidence excerpts.
4. Reload each active route at desktop and mobile widths. Confirm old account routes are 404, no Supabase bundle/config/network calls occur, and no offer text enters localStorage or sessionStorage.
5. Send synthetic sensitive sentinel text through the API, inspect proxy logs and temporary storage, and verify that the server does not persist the document.

Current blockers: Docker Desktop has no available daemon and WSL is absent in this workspace, so image build, container health, container OCR/MiniLM and ARM64 runtime remain unverified; native Linux Tesseract integration now passes but container OCR remains unverified; public asset and source-derived dataset rights and a source license need review; the unresolved Pillow advisory needs a release-time decision. Live TLS/hosting, reverse-proxy body/logging controls and production edge rate limits also remain unverified. No deployment, GitHub push or paid resource creation has occurred.
