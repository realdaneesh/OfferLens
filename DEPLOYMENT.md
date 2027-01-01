# OfferLens deployment readiness

This document prepares a private deployment. No hosted service was purchased or deployed for this phase. The backend can serve guest analysis without Supabase. Saved history needs a separately configured Supabase project and the Phase 8 migration.

## Build and run the API container

Build from the repository root after provisioning the pinned MiniLM assets with `python -m ml.download_model` in `backend/`. The Docker build copies the local ONNX model, tokenizer and selected classifier. Runtime requests never download models or use an inference API. The build installs Tesseract with English and orientation data, checks that the selected model loads, then runs as UID 10001. The image is configured for one Uvicorn worker because each additional worker loads another model copy.

```powershell
docker build -f backend/Dockerfile -t offerlens-api:local .
docker run --rm --name offerlens-api --read-only --tmpfs /tmp:rw,nosuid,size=512m `
  --cpus=2 --memory=1g --pids-limit=128 --security-opt no-new-privileges `
  --env-file backend/.env.example -p 127.0.0.1:8000:8000 offerlens-api:local
```

Check `http://127.0.0.1:8000/health` and `docker inspect --format '{{.State.Health.Status}}' offerlens-api`. The example env file allows only the development frontend origins. For production, create an untracked env file from `backend/.env.production.example`, set the exact HTTPS frontend origin in `CORS_ORIGINS`, and pass that file with `--env-file`. Expose the container only through an HTTPS reverse proxy. Set the proxy's request body ceiling to at most 6 MiB, disable request and response body logging, and enforce per-client limits at the edge. The container ignores forwarded headers by default, so an ingress proxy appears as one peer to the in-process limiter. Configure an exact trusted proxy address before relying on forwarded client IPs. Never trust arbitrary `X-Forwarded-For` headers.

The container uses a read-only root with a temporary `/tmp` for OCR subprocess files. Do not mount a persistent uploads directory. Avoid access logs that include sensitive query strings or payloads. Keep the health endpoint reachable only through the intended infrastructure path.

## Frontend and Supabase

Copy `frontend/.env.production.example` to the untracked `frontend/.env.production`. Set the HTTPS API URL, Supabase project URL and **publishable** key, then run `npm ci` and `npm run build` in `frontend/`. Serve `frontend/dist/` over HTTPS with an HTML fallback to `index.html` for client routes. Do not put a Supabase service-role key or another secret in any `VITE_` variable. Vite embeds these values in public browser code.

Apply `supabase/migrations/202612310001_history.sql` to the intended Supabase project. Configure the production Site URL and allow `/auth/callback` and `/reset-password` redirect URLs in Supabase Auth. Configure Google OAuth through Supabase if that login option is offered. Run `supabase/tests/history_rls.sql` against a disposable local Supabase database before enabling saved history. The browser calls Supabase under RLS. FastAPI has no protected history endpoints and does not verify user tokens for public guest analysis.

## Processing limits and overload

The API reads no more than 5 MiB per upload plus bounded multipart overhead, 25 PDF pages, 24 megapixels per image, or 100,000 text characters. PDF OCR is limited to 12 seconds per page and 60 seconds per document. Request body reading has a 10-second deadline. Extraction and analysis have separate thread pools with 2 and 4 running workers, plus queues of 2 and 4 respectively. They return HTTP 503 with `Retry-After: 2` when full. A timed-out running task retains its slot until it actually finishes. Text analysis has a 20-second API deadline; extraction has 65 seconds. Rate limits are 120 analysis and 60 upload requests per peer per minute, plus 600 across the worker. Company Check has its own limits. These counters are **per worker**, so use edge limits in a multi-worker or multi-instance deployment.

When the topic model is unavailable, busy, or fails, deterministic findings remain and the report explains the fallback. A brief model-slot wait reduces fallbacks during ordinary bursts. Duplicate clause wording is scored once per document and never cached across users. Model and OCR times are returned as aggregate duration fields and `Server-Timing`, without recording document text. CPU work runs off the FastAPI event loop. A native PDF call stuck inside a thread cannot be forcibly killed by an HTTP timeout; a production worker supervisor must restart an unhealthy worker. Separate process isolation is a future hardening step for hostile files.

## Measured capacity

The reproducible harness is `backend/ml/concurrent_benchmark.py`; raw measurements are in [`backend/benchmarks/phase9.json`](backend/benchmarks/phase9.json). It launched one local Uvicorn worker on Windows 11 with an Intel CPU exposing 12 logical processors. Each text request contained 20 synthetic clauses. Each level sent 32 requests. Tests were sequential by level, so these figures are a small local sample, not a service-level guarantee. Rates below count **successful** responses per second. Baseline 4+ client throughput appeared high because most requests skipped the model.

| Clients | Before model / 32 | Before successful req/s | Before avg / p95 ms | After model / 32 | After success / failure | After successful req/s | After avg / p95 ms |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 32 | 3.91 | 256 / 344 | 32 | 32 / 0 | 3.83 | 261 / 370 |
| 2 | 32 | 6.43 | 307 / 426 | 32 | 32 / 0 | 6.74 | 294 / 401 |
| 4 | 4 | 50.66 | 75 / 323 | 32 | 32 / 0 | 6.83 | 555 / 681 |
| 8 | 4 | 50.04 | 145 / 370 | 30 | 32 / 0 | 6.87 | 1052 / 1522 |
| 16 | 4 | 44.07 | 261 / 475 | 8 | 8 / 24 (503) | 6.89 | 205 / 964 |

At 16 clients the overall average includes fast 503 rejections. Successful model responses had p95 of 1135 ms. The optimized worker had 292 MiB ready RSS and 308 MiB peak sampled RSS for the text load. Mean model inference ranged from 242 to 302 ms by level, with p95 from 307 to 453 ms. Baseline model-only times were not instrumented, so direct before/after inference timing is unavailable. The same model weights were used.

The post-change OCR test used the same synthetic scanned PDF. It sent 8 requests at levels 1–8, and 16 requests at level 16. OCR durations are Tesseract plus preprocessing; the peak includes the API worker and child OCR processes.

| OCR clients | Success / failure | Successful req/s | Response p95 ms | Mean OCR ms | Peak process tree MiB |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 8 / 0 | 0.42 | 2412 | 2128 | 433 |
| 2 | 8 / 0 | 0.79 | 2620 | 2212 | 554 |
| 4 | 8 / 0 | 0.76 | 5297 | 2311 | 555 |
| 8 | 4 / 4 (503) | 0.74 | 5293 | 2341 | 555 |
| 16 | 4 / 12 (503) | 0.74 | 5299 | 2385 | 556 |

Sequential OCR took 1966–2241 ms inside processing in the first post-change run and 2079–2213 ms in the second. No pre-change OCR timings were captured. The model assets occupy 86.7 MiB on disk. The local Windows Python site-packages occupy 405.9 MiB and the local Windows OCR bundle occupies 173.8 MiB. Linux image size remains unmeasured because Docker was unavailable. For this tested one-worker workload, start with **2 vCPU and 1 GiB RAM** and verify headroom with real documents before allowing public traffic. Two workers will load two model copies; **2 GiB RAM and 4 vCPU** is a provisional starting point, not a measured two-worker result. Reserve at least 2 GiB of image storage until the Linux image is measured. Memory and processing time can be higher for full 25-page PDFs or 24-megapixel images.

To reproduce the benchmark without modifying the local model evaluation, copy `backend/ml/evaluation.json` to a temporary JSON file and run `python -m ml.concurrent_benchmark --metrics <temporary-file>` from `backend/`, with Tesseract configured. Raw example-level evaluation JSON is excluded from public Git until source redistribution rights are reviewed. The benchmark raises its per-worker rate limits only for its synthetic test process.

## Security review and remaining checks

- CORS accepts explicit HTTP(S) origins only. API authentication is not required for guest analysis. Supabase owns account sessions and enforces history access through the Phase 8 RLS policies. The migration and isolation test were reviewed but could not be executed here because there are no Supabase credentials or running local database. Live email login, Google redirects, expiry, save/delete, and cross-account isolation remain unverified.
- Company Check validates domains and uses DNS plus fixed allowlisted RDAP endpoints without following redirects. It never visits a URL taken from an offer. Upload parsing and PDF analysis use memory, and no request body, uploaded file or extracted text is written to application logs or permanent application storage. Tesseract's Python wrapper uses temporary OS files during OCR and normally removes them afterward. A process crash may leave such files on a normal disk; the container's `/tmp` tmpfs makes them nonpersistent. Explicit saved history contains only selected structured results and optional short evidence excerpts.
- `npm audit` reported **0** known frontend advisories on 2027-01-01. `pip-audit` found two affected backend packages before remediation. Upgrading pypdf from 6.21.4 to 7.4.2 removed its crafted-CMap memory advisory ([GHSA-vxwm-8m4v-3m2w](https://github.com/advisories/GHSA-vxwm-8m4v-3m2w)); all backend tests passed afterward. Pillow 13.0.0 still has [CVE-2026-137940](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9), with no fixed version reported by the audit. Its reported trigger involves TIFF mode-I data and ImageMath division or modulo. OfferLens accepts only PNG, JPEG and WebP and does not call ImageMath, which limits exposure in the current path. Recheck the advisory before deployment and upgrade when a fix is released.
- A Docker build and container health test remain unverified because the Docker daemon is not running on this machine. Dependency audits are time-sensitive and must be repeated before release. The one-worker rates here should not be extrapolated to internet traffic or multi-worker scaling.

## Production checklist

- [ ] Build and start the image on a Linux Docker host. Confirm model startup, OCR English and orientation data, `/health`, non-root UID and memory limits.
- [ ] Pin the verified Python base image digest and dependency versions, then scan the built Linux image for OS and Python advisories.
- [ ] Benchmark representative native, scanned, mixed and poor-quality documents with production sized files. Adjust pool sizes and container memory using those measurements.
- [ ] Place the API behind HTTPS, a request-size cap and a shared edge rate limiter. Configure only exact trusted proxy IPs if forwarding client addresses.
- [ ] Set exact frontend and API origins, production Auth redirects, and a publishable Supabase key. Keep all private keys outside frontend builds.
- [ ] Apply migrations to the intended project, run the RLS isolation test, and verify two real test accounts cannot read, update or delete each other's history.
- [ ] Verify email confirmation, Google OAuth, password recovery, expiry, guest analysis, save, reopen, export and deletion against the configured project.
- [ ] Re-run backend tests, frontend tests, lint, build, npm audit and pip-audit. Review the remaining Pillow advisory and any new findings.
- [ ] Check logs, temporary files, proxy configuration and crash behavior with synthetic sensitive content before accepting public documents.

## Phase 10A release configuration

### Vercel and Supabase

Set the Vercel project **Root Directory** to `frontend`, Framework Preset to Vite, Build Command to `npm run build`, and Output Directory to `dist`. `frontend/vercel.json` provides the history fallback for `/analyse`, `/compare`, `/dashboard`, `/auth/callback` and `/reset-password`, following [Vercel's Vite SPA guidance](https://vercel.com/docs/frameworks/frontend/vite). The three frontend variables in `frontend/.env.production.example` are public build-time values. Set `VITE_API_BASE_URL` to the exact public `https://` API origin without a trailing path. Rebuild after changing a variable. A production build without that value cannot call the API; an HTTP value is rejected by the browser client.

Set `APP_ENV=production` and `CORS_ORIGINS=["https://YOUR_FRONTEND_DOMAIN"]` in the **private** backend environment. Production startup rejects HTTP CORS origins. Use the actual Vercel production/custom domain rather than a wildcard; add an individual HTTPS preview origin only when explicitly needed. The API container listens on HTTP internally. Terminate public HTTPS at a trusted reverse proxy, forward to the container over a private network, and set HSTS on the public frontend and API after HTTPS works. Do not expose port 8000 directly to the internet. The current API has no secure-cookie flow; Supabase browser Auth uses HTTPS endpoints.

In Supabase Auth, set the Site URL to the final frontend origin. Add exactly `https://YOUR_FRONTEND_DOMAIN/auth/callback` and `https://YOUR_FRONTEND_DOMAIN/reset-password` to allowed redirect URLs. Configure Google OAuth through Supabase and its provider console using the callback URL supplied by Supabase. Apply `supabase/migrations/202612310001_history.sql`, then run `supabase/tests/history_rls.sql` against a disposable database and test two accounts on the live project. Use only the publishable key in Vercel; keep service-role/database credentials outside the browser. There are no Supabase server secrets in FastAPI.

### ARM64 readiness

A Python 3.13 `pip install --dry-run --ignore-installed --only-binary=:all:` resolution against `manylinux_2_28_aarch64` and `manylinux2014_aarch64` succeeded for every requirement in `backend/requirements.txt`, including scikit-learn 1.10.0, ONNX Runtime 1.32.0, tokenizers 0.23.3, pypdfium2 and Pillow. This proves suitable wheel metadata is published; it does **not** prove native startup or inference on an Ampere host. The Docker base has an official ARM64 variant, and Debian Bookworm publishes ARM64 Tesseract packages. The runtime stores a platform-neutral ONNX graph and tokenizer JSON, but the Python wheels and PDFium/Tesseract libraries are architecture-specific.

When Docker and an ARM64 host are available, run `docker build --platform linux/arm64 -f backend/Dockerfile -t offerlens-api:arm64 .` after provisioning model assets. Start it with `--read-only --tmpfs /tmp:rw,nosuid,size=512m`, private port binding, production env, and a memory/CPU cap. Confirm `docker inspect --format '{{.State.Health.Status}}' <container>`, `curl /health`, `tesseract --list-langs`, a real scanned fixture, and a text analysis response with `classification_status=model`. Measure image size, startup time, OCR/model latency and peak memory on that host. A cross-build under emulation is useful but is not a substitute for a native Ampere smoke test.

### Publication audit

The root `.gitignore` excludes `.env` variants, virtual environments, `node_modules`, build output, uploads, document directories, PDFs/office documents, screenshots, agent runtime files, raw independent evaluation sets, example-level reports and the large upstream model assets. The synthetic dataset and small project-trained classifier artifact remain candidates for Git. `THIRD_PARTY_LICENSES/NOTICE.md` records direct package licenses and model attribution; the Apache 2.0 license accompanies the model in the container. Source-derived paraphrase rights remain unverified. Confirm ownership and public redistribution permission for the supplied cinematic PNG assets before publishing a public repository. Generate an SBOM from the actual built Linux image, including transitive/native dependencies, before release.

### Final smoke tests

1. Run backend unit tests, frontend tests, lint, production build, `npm audit`, `pip-audit`, and image/OS vulnerability scans. Recheck the unresolved Pillow advisory.
2. On the target ARM64 container, verify model startup, Tesseract languages, health status, OCR and a deterministic fallback response with `ML_ENABLED=false`.
3. Through the public HTTPS origins, confirm `/health`, native PDF extraction, scanned PDF/image OCR correction, analysis, evidence highlighting, Company Check and a three-offer comparison. Confirm a 5+ MiB upload and overload return readable errors.
4. Deep-link to `/analyse`, `/compare`, `/dashboard`, `/auth/callback` and `/reset-password` after a hard reload. Check desktop and mobile widths and ensure no mixed-content requests.
5. Use two independent accounts to test email confirmation, Google OAuth, password recovery, expiry, save/reopen/export/delete, and cross-account read/update/delete isolation. Verify guest analysis without signing in.
6. Inspect proxy and application logs and temporary storage using synthetic sentinel text. Confirm full documents are not persisted and saved evidence requires explicit consent.

Current blockers: the Docker daemon is unavailable here, so no Linux/ARM image, health or OCR runtime was tested; Supabase credentials and a database are absent, so live Auth/OAuth and RLS remain unverified; source-derived evaluation text and user-provided visual assets need redistribution clearance; the project owner has not selected a public source-code license; the unresolved Pillow advisory needs a release-time decision. No hosting was purchased, no public deployment occurred, and nothing was pushed to GitHub.
