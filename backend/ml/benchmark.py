import argparse
import json
from pathlib import Path
from time import perf_counter

import psutil

from app.services.classifier import LocalClassifier
from .dataset import read_split
from .rules_baseline import classify_rules


def benchmark(kind: str, artifact: Path, assets: Path) -> dict:
    process = psutil.Process()
    documents = [row.text for row in read_split("validation")]
    document = documents[:20]
    before = process.memory_info().rss
    started = perf_counter()
    classify = classify_rules if kind == "rules" else LocalClassifier(artifact, assets).classify
    classify(document)
    startup_ms = (perf_counter() - started) * 1000
    idle = process.memory_info().rss
    durations = []
    samples = []
    for _ in range(24):
        start = perf_counter()
        classify(document)
        durations.append((perf_counter() - start) * 1000)
        info = process.memory_info()
        samples.append(max(info.rss, getattr(info, "peak_wset", 0)))
    durations.sort()
    mib = 1024 * 1024
    return {
        "clauses_per_batch": len(document), "iterations": len(durations),
        "p50_ms": round((durations[11] + durations[12]) / 2, 3),
        "p95_ms": round(durations[22], 3), "load_and_warm_ms": round(startup_ms, 3),
        "baseline_rss_mib": round(before / mib, 2), "ready_rss_mib": round(idle / mib, 2),
        "peak_rss_mib": round(max(samples) / mib, 2),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("kind", choices=["rules", "tfidf", "minilm", "hybrid"])
    parser.add_argument("artifact", type=Path)
    parser.add_argument("assets", type=Path)
    args = parser.parse_args()
    print(json.dumps(benchmark(args.kind, args.artifact, args.assets)))
