"""HTTP release probe using generated offer documents only.

Run from backend/: python -m scripts.release_probe [--url http://127.0.0.1:8000]
Without --url, starts an isolated production-configured local Uvicorn worker.
"""

import argparse
import json
import os
import platform
import socket
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryFile
from time import perf_counter, sleep

import httpx
import psutil

from ml.concurrent_benchmark import scenario
from ml.dataset import read_split
from tests.ocr_fixtures import encode_image, offer_image, scan_pdf
from tests.pdf_fixtures import sample_pdf

ROOT = Path(__file__).resolve().parents[1]
MIB = 1024 * 1024
ORIGIN = "https://offerlens.example"


def free_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def actual_worker(launcher: subprocess.Popen) -> psutil.Process:
    parent = psutil.Process(launcher.pid)
    children = parent.children(recursive=True)
    return max([parent, *children], key=lambda process: process.memory_info().rss)


@contextmanager
def local_worker(*, analysis_limit: int = 10000):
    port = free_port()
    env = {
        **os.environ,
        "APP_ENV": "production",
        "CORS_ORIGINS": json.dumps([ORIGIN]),
        "API_ANALYSIS_PER_MINUTE": str(analysis_limit),
        "API_UPLOAD_PER_MINUTE": "10000",
        "API_GLOBAL_PER_MINUTE": "10000",
        "ML_ENABLED": "true" if analysis_limit > 3 else "false",
    }
    with TemporaryFile(mode="w+b") as log:
        started = perf_counter()
        worker = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1",
             "--port", str(port), "--workers", "1", "--no-access-log", "--no-proxy-headers"],
            cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT,
        )
        try:
            with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=75, trust_env=False) as client:
                deadline = perf_counter() + 40
                while perf_counter() < deadline and worker.poll() is None:
                    try:
                        if client.get("/health", timeout=0.5).status_code == 200:
                            yield client, actual_worker(worker), round((perf_counter() - started) * 1000, 2), log
                            break
                    except httpx.RequestError:
                        pass
                    sleep(0.1)
                else:
                    log.seek(0)
                    raise RuntimeError(f"Worker failed to start: {log.read(1500)!r}")
        finally:
            if worker.poll() is None:
                parent = psutil.Process(worker.pid)
                for child in reversed(parent.children(recursive=True)):
                    try:
                        child.terminate()
                    except psutil.NoSuchProcess:
                        pass
                worker.terminate()
                try:
                    worker.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    worker.kill()
                    worker.wait()


def check_document_routes(client: httpx.Client, *, require_ocr: bool, origin: str = ORIGIN) -> dict:
    sentinel = "PRIVATE_OFFER_SENTINEL_10C"
    native = client.post("/api/extract-pdf", files={"file": (
        "generated-offer.pdf", sample_pdf("Company: Cedar Research\nJob Title: Research Intern\nMonthly stipend: INR 24,000"),
        "application/pdf",
    )})
    assert native.status_code == 200 and native.json()["pages"][0]["method"] == "text", native.text

    analysis = client.post("/api/analyse-text", json={"text": native.json()["text"]})
    assert analysis.status_code == 200, analysis.text
    assert analysis.json()["classification_status"] == "model", analysis.text
    assert analysis.json()["details"]["company_name"]["value"] == "Cedar Research"

    scanned = client.post("/api/extract-pdf", files={"file": (
        "generated-scan.pdf", scan_pdf(), "application/pdf",
    )})
    with offer_image() as image:
        image_bytes = encode_image(image)
    image_result = client.post("/api/extract-image", files={"file": (
        "generated-offer.png", image_bytes, "image/png",
    )})
    if require_ocr:
        assert scanned.status_code == 200 and scanned.json()["pages"][0]["method"] == "ocr", scanned.text
        assert image_result.status_code == 200 and image_result.json()["pages"][0]["method"] == "ocr", image_result.text
        assert "Cedar Research" in scanned.json()["text"], scanned.text
        assert "Cedar Research" in image_result.json()["text"], image_result.text

    oversized_text = client.post("/api/analyse-text", json={"text": "x" * 100_001})
    oversized_pdf = client.post("/api/extract-pdf", files={"file": (
        "too-large.pdf", b"%PDF-" + b"x" * (5 * 1024 * 1024), "application/pdf",
    )})
    invalid_pdf = client.post("/api/extract-pdf", files={"file": (
        "invalid.pdf", sentinel.encode(), "application/pdf",
    )})
    assert oversized_text.status_code == 413, oversized_text.text
    assert oversized_pdf.status_code == 413, oversized_pdf.text
    assert invalid_pdf.status_code in (400, 422) and sentinel not in invalid_pdf.text, invalid_pdf.text

    allowed = client.get("/health", headers={"Origin": origin})
    denied = client.get("/health", headers={"Origin": "https://unlisted.example"})
    assert allowed.headers.get("access-control-allow-origin") == origin
    assert "access-control-allow-origin" not in denied.headers
    assert native.headers.get("cache-control") == "no-store"
    assert analysis.headers.get("cache-control") == "no-store"

    return {
        "native_pdf": native.status_code,
        "ocr_required": require_ocr,
        "model_status": analysis.json()["classification_status"],
        "model_inference_ms": analysis.json()["model_inference_ms"],
        "scanned_pdf": {"status": scanned.status_code, "elapsed_ms": round(scanned.elapsed.total_seconds() * 1000, 2), "method_or_code": (
            scanned.json()["pages"][0]["method"] if scanned.status_code == 200 else scanned.json()["detail"]["code"]
        )},
        "image_ocr": {"status": image_result.status_code, "elapsed_ms": round(image_result.elapsed.total_seconds() * 1000, 2), "method_or_code": (
            image_result.json()["pages"][0]["method"] if image_result.status_code == 200 else image_result.json()["detail"]["code"]
        )},
        "text_size_status": oversized_text.status_code,
        "upload_size_status": oversized_pdf.status_code,
        "invalid_pdf_status": invalid_pdf.status_code,
        "allowed_cors": allowed.headers.get("access-control-allow-origin"),
        "unlisted_cors_denied": "access-control-allow-origin" not in denied.headers,
        "private_sentinel_not_echoed": sentinel not in invalid_pdf.text,
        "response_cache_control": "no-store",
    }


def run_local(*, require_ocr: bool = False) -> dict:
    with local_worker() as (client, process, startup_ms, log):
        readiness = check_document_routes(client, require_ocr=require_ocr)
        payload = "\n".join(row.text for row in read_split("validation")[:20])
        warm = client.post("/api/analyse-text", json={"text": payload})
        assert warm.status_code == 200 and warm.json()["classification_status"] == "model"
        ready_rss = round(process.memory_info().rss / MIB, 2)
        levels = [scenario(client, process, payload, level, 32) for level in (1, 2, 4, 8, 16)]
        log.flush()
        log.seek(0)
        log_text = log.read().decode("utf-8", errors="replace")

    with local_worker(analysis_limit=3) as (client, _, _, rate_log):
        responses = [client.post("/api/analyse-text", json={"text": "Company: Cedar Research"}) for _ in range(4)]
        rate = {"statuses": [response.status_code for response in responses],
                "retry_after": responses[-1].headers.get("retry-after")}
        assert rate == {"statuses": [200, 200, 200, 429], "retry_after": "60"}, rate
        rate_log.flush()
        rate_log.seek(0)
        rate_log_text = rate_log.read().decode("utf-8", errors="replace")

    result = {
        "scope": "Native worker, not Docker; generated test documents only.",
        "platform": platform.platform(),
        "logical_cpus": psutil.cpu_count(),
        "startup_to_health_ms": startup_ms,
        "ready_worker_rss_mib": ready_rss,
        "checks": readiness,
        "concurrency": levels,
        "rate_limit": rate,
        "private_sentinel_absent_from_worker_logs": "PRIVATE_OFFER_SENTINEL_10C" not in log_text + rate_log_text,
    }
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", help="Probe a running API, for example a local Docker container")
    parser.add_argument("--origin", default=ORIGIN, help="Expected allowed CORS origin for --url")
    parser.add_argument("--require-ocr", action="store_true", help="Fail unless scanned PDF and image OCR succeed")
    parser.add_argument("--benchmark", action="store_true", help="Run 32 text requests at 1, 2, 4, 8 and 16 clients")
    parser.add_argument("--output", type=Path, help="Write the aggregate JSON to this path; defaults to stdout only")
    args = parser.parse_args()
    if args.url:
        with httpx.Client(base_url=args.url, timeout=75, trust_env=False) as client:
            result = {"scope": "External HTTP functional probe; no process CPU or RAM measurements.",
                      "checks": check_document_routes(client, require_ocr=args.require_ocr, origin=args.origin)}
            if args.benchmark:
                payload = "\n".join(row.text for row in read_split("validation")[:20])
                result["concurrency"] = [scenario(client, None, payload, level, 32)
                                         for level in (1, 2, 4, 8, 16)]
    else:
        result = run_local(require_ocr=args.require_ocr)
    rendered = json.dumps(result, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    print(rendered, end="")
