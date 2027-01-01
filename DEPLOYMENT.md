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
docker build -f backend/Dockerfile -t offerlens-api:local .
docker run --rm --name offerlens-api --read-only --tmpfs /tmp:rw,nosuid,size=512m `
  --cpus=2 --memory=1g --pids-limit=128 --security-opt no-new-privileges `
  --env-file backend/.env.example -p 127.0.0.1:8000:8000 offerlens-api:local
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

The Phase 10A package audit found zero npm advisories and one unresolved Pillow 13.0.0 advisory, [CVE-2026-137940](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9), without a reported fix. Its reported trigger involves TIFF mode-I and ImageMath; OfferLens accepts PNG/JPEG/WebP and does not call ImageMath. Recheck before release. Source-derived evaluation paraphrases and raw example-level reports remain excluded from Git pending redistribution review. The supplied cinematic PNG assets need ownership/publication confirmation. A public source-code license has not been selected.

## Release smoke checklist

1. Run `python -m unittest discover -s tests -v` from `backend/`, then `npm test`, `npm run lint`, `npm run build`, and `npm run smoke:browser` from `frontend/`. The browser script needs Chrome on Windows and writes ignored screenshots to `screenshots/phase10b/`. Re-run `npm audit`, `python -m pip_audit`, and scan the built Linux image.
2. On the actual ARM64 host, confirm non-root UID, `/health`, model startup, Tesseract languages, OCR, deterministic fallback with `ML_ENABLED=false`, and memory limits.
3. Through HTTPS, test PDF and image upload, OCR correction, evidence highlighting, Company Check, comparison of three offers, and JSON exports with and without evidence excerpts.
4. Reload each active route at desktop and mobile widths. Confirm old account routes are 404, no Supabase bundle/config/network calls occur, and no offer text enters localStorage or sessionStorage.
5. Send synthetic sensitive sentinel text through the API, inspect proxy logs and temporary storage, and verify that the server does not persist the document.

Current blockers: Docker is unavailable in this workspace, so the image and native ARM64 runtime are unverified; the real Tesseract integration test skips without a local executable; public asset and source-derived dataset rights still need review; the unresolved Pillow advisory needs a release-time decision. No deployment, GitHub push or paid resource creation has occurred.
