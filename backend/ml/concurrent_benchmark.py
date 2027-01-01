import argparse
import json
import os
import platform
import socket
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event, Thread
from time import perf_counter, sleep

import httpx
import numpy as np
import psutil

from .dataset import ROOT, read_split, sha256

MIB = 1024 * 1024


def percentile(values, quantile):
    return round(float(np.percentile(values, quantile)), 3) if values else None


def scenario(client, process, payload, concurrency, requests):
    stop = Event()
    samples = [process.memory_info().rss] if process is not None else []

    def monitor():
        while not stop.wait(0.02):
            samples.append(process.memory_info().rss)

    def request(_):
        started = perf_counter()
        try:
            response = client.post("/api/analyse-text", json={"text": payload})
            data = response.json() if response.is_success else {}
            return {
                "status": response.status_code,
                "model": bool(data.get("clause_classification")),
                "model_ms": data.get("model_inference_ms"),
                "fallback": data.get("fallback_reason"),
                "latency_ms": (perf_counter() - started) * 1000,
            }
        except httpx.RequestError:
            return {"status": None, "model": False, "model_ms": None, "fallback": None,
                    "latency_ms": (perf_counter() - started) * 1000}

    sampler = Thread(target=monitor, daemon=True) if process is not None else None
    if sampler is not None:
        sampler.start()
    cpu_before = process.cpu_times() if process is not None else None
    started = perf_counter()
    try:
        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            results = list(pool.map(request, range(requests)))
    finally:
        stop.set()
        if sampler is not None:
            sampler.join()
    wall = perf_counter() - started
    cpu_after = process.cpu_times() if process is not None else None
    latencies = [row["latency_ms"] for row in results]
    classified = [row["latency_ms"] for row in results if row["model"]]
    model_ms = [row["model_ms"] for row in results if row["model_ms"] is not None]
    successes = sum(row["status"] == 200 for row in results)
    return {
        "concurrency": concurrency, "requests": requests, "successes": successes,
        "http_or_transport_errors": requests - successes, "model_responses": len(classified),
        "status_counts": dict(Counter(str(row["status"]) for row in results)),
        "fallback_counts": dict(Counter(row["fallback"] for row in results if row["fallback"])),
        "rules_only_responses": successes - len(classified),
        "model_response_fraction": round(len(classified) / requests, 3),
        "p50_ms": percentile(latencies, 50), "p95_ms": percentile(latencies, 95),
        "average_ms": round(sum(latencies) / len(latencies), 3),
        "model_p95_ms": percentile(classified, 95),
        "model_inference_average_ms": round(sum(model_ms) / len(model_ms), 3) if model_ms else None,
        "model_inference_p95_ms": percentile(model_ms, 95),
        "requests_per_second": round(requests / wall, 2),
        "successful_requests_per_second": round(successes / wall, 2),
        "model_responses_per_second": round(len(classified) / wall, 2),
        "worker_cpu_cores_used": round(
            (cpu_after.user + cpu_after.system - cpu_before.user - cpu_before.system) / wall, 2,
        ) if cpu_before is not None and cpu_after is not None else None,
        "peak_sampled_worker_rss_mib": round(max(samples) / MIB, 2) if samples else None,
    }


def process_tree_rss(process):
    try:
        members = [process, *process.children(recursive=True)]
        return sum(member.memory_info().rss for member in members if member.is_running())
    except psutil.Error:
        return process.memory_info().rss


def ocr_scenario(client, process, document, concurrency):
    requests = max(8, concurrency)
    stop = Event()
    memory = [process_tree_rss(process)]

    def monitor():
        while not stop.wait(0.02):
            memory.append(process_tree_rss(process))

    def request(_):
        started = perf_counter()
        try:
            response = client.post(
                "/api/extract-pdf", files={"file": ("synthetic-scan.pdf", document, "application/pdf")}, timeout=70,
            )
            return response.status_code, (perf_counter() - started) * 1000, (
                response.json().get("ocr_duration_ms") if response.is_success else None
            )
        except httpx.RequestError:
            return None, (perf_counter() - started) * 1000, None

    sampler = Thread(target=monitor, daemon=True)
    sampler.start()
    started = perf_counter()
    try:
        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            results = list(pool.map(request, range(requests)))
    finally:
        stop.set()
        sampler.join()
    wall = perf_counter() - started
    latencies = [latency for _, latency, _ in results]
    ocr_times = [ocr for _, _, ocr in results if ocr is not None]
    successes = sum(status == 200 for status, _, _ in results)
    return {
        "concurrency": concurrency, "requests": requests, "successes": successes,
        "failed_requests": requests - successes,
        "status_counts": dict(Counter(str(status) for status, _, _ in results)),
        "average_ms": round(sum(latencies) / len(latencies), 3), "p95_ms": percentile(latencies, 95),
        "ocr_average_ms": round(sum(ocr_times) / len(ocr_times), 3) if ocr_times else None,
        "ocr_p95_ms": percentile(ocr_times, 95),
        "requests_per_second": round(requests / wall, 2),
        "successful_requests_per_second": round(successes / wall, 2),
        "peak_sampled_process_tree_rss_mib": round(max(memory) / MIB, 2),
    }


def wait_for_worker(client, worker):
    deadline = perf_counter() + 30
    while perf_counter() < deadline and worker.poll() is None:
        try:
            if client.get("/health", timeout=0.5).is_success:
                return
        except httpx.RequestError:
            pass
        sleep(0.1)
    raise RuntimeError("Benchmark worker did not start.")


def benchmark(artifact, assets, expected_model):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    rows = read_split("validation")[:20]
    payload = "\n".join(row.text for row in rows)
    env = {
        **os.environ, "ML_ENABLED": "true", "ML_MODEL_PATH": str(artifact.resolve()),
        "ML_ASSETS_PATH": str(assets.resolve()),
        "API_ANALYSIS_PER_MINUTE": "10000", "API_UPLOAD_PER_MINUTE": "10000",
        "API_GLOBAL_PER_MINUTE": "10000",
    }
    worker = subprocess.Popen([
        sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1",
        "--port", str(port), "--workers", "1", "--no-access-log", "--log-level", "warning",
    ], cwd=ROOT.parent, env=env)
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=15) as client:
            wait_for_worker(client, worker)
            warm = client.post("/api/analyse-text", json={"text": payload})
            warm.raise_for_status()
            analysis = warm.json().get("clause_classification")
            if not analysis or analysis["model"] != expected_model:
                raise RuntimeError("The benchmark worker did not load the selected classifier.")
            launcher = psutil.Process(worker.pid)
            # Windows virtual environments redirect Python through a launcher.
            children = launcher.children(recursive=True)
            process = max([launcher, *children], key=lambda item: item.memory_info().rss)
            ready = round(process.memory_info().rss / MIB, 2)
            scenarios = [scenario(client, process, payload, level, 32) for level in (1, 2, 4, 8, 16)]
            from tests.ocr_fixtures import scan_pdf

            ocr_samples = []
            ocr_stop = Event()
            ocr_memory = [process.memory_info().rss]

            def sample_ocr_memory():
                while not ocr_stop.wait(0.02):
                    ocr_memory.append(process.memory_info().rss)

            ocr_sampler = Thread(target=sample_ocr_memory, daemon=True)
            ocr_sampler.start()
            try:
                for _ in range(3):
                    started = perf_counter()
                    response = client.post("/api/extract-pdf", files={"file": ("synthetic-scan.pdf", scan_pdf(), "application/pdf")}, timeout=70)
                    ocr_samples.append({
                        "status": response.status_code,
                        "response_ms": round((perf_counter() - started) * 1000, 3),
                        "ocr_ms": response.json().get("ocr_duration_ms") if response.is_success else None,
                    })
            finally:
                ocr_stop.set()
                ocr_sampler.join()
            ocr_concurrency = [ocr_scenario(client, process, scan_pdf(), level) for level in (1, 2, 4, 8, 16)]
            return {
                "model": expected_model, "workers": 1, "clauses_per_request": analysis["total_clauses"],
                "scope": "Concurrent synthetic HTTP text analysis plus separate sequential and concurrent synthetic scanned-PDF OCR.",
                "platform": platform.platform(), "cpu": os.environ.get("PROCESSOR_IDENTIFIER") or platform.processor(),
                "logical_cpus": psutil.cpu_count(), "ready_worker_rss_mib": ready,
                "scenarios": scenarios,
                "synthetic_ocr": ocr_samples,
                "ocr_peak_sampled_worker_rss_mib": round(max(ocr_memory) / MIB, 2),
                "concurrent_ocr": ocr_concurrency,
            }
    finally:
        if worker.poll() is None:
            for child in reversed(psutil.Process(worker.pid).children(recursive=True)):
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Benchmark simultaneous requests against a local FastAPI worker.")
    parser.add_argument("--metrics", type=Path, default=ROOT / "evaluation.json")
    parser.add_argument("--artifact", type=Path, default=ROOT / "artifacts" / "selected.joblib")
    parser.add_argument("--assets", type=Path, default=ROOT / "assets" / "minilm")
    args = parser.parse_args()
    report = json.loads(args.metrics.read_text(encoding="utf-8"))
    if sha256(args.artifact) != report["selected_artifact_sha256"]:
        raise ValueError("The benchmark artifact does not match the evaluation report.")
    result = benchmark(args.artifact, args.assets, report["selected"])
    report["concurrent_http"] = result
    args.metrics.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
