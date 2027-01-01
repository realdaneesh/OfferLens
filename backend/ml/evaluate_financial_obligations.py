"""Compare the Phase 5C defaults with Phase 5D financial detection."""
import argparse
import csv
import json
import platform
from pathlib import Path
from time import perf_counter

import numpy as np
import psutil

from app.services.concerns import scan_concerns
from app.services.financial_obligations import FINANCIAL_CATEGORIES, scan_offer_concerns
from .dataset import ROOT, Example, read_split, sha256, verify_splits
from .evaluate_concerns import FIRST_HOLDOUT, FIRST_HOLDOUT_HASH, HOLDOUT as PHASE5C_HOLDOUT
from .evaluate_concerns import HOLDOUT_HASH as PHASE5C_HOLDOUT_HASH
from .evaluate_concerns import metrics, public_split

DEVELOPMENT = ROOT / "data" / "synthetic" / "financial_obligation_development.psv"
FIRST_FINANCIAL_HOLDOUT = ROOT / "data" / "independent" / "financial_obligation_holdout.psv"
FIRST_FINANCIAL_HASH = "aaa2eec53eb8e8be5aab4d676984793a05b6e47cae8cd1cec0d8e151df7907db"
HOLDOUT = ROOT / "data" / "independent" / "financial_obligation_final_holdout.psv"
HOLDOUT_HASH = "ab5d3e1777770e2255dd83f65362b435847196c2e446b911533f94b4fd46512c"
METHODS = ("phase5c", "phase5d")
FIELDS = ("amount", "condition", "responsible_party", "duration")


def development_data():
    with DEVELOPMENT.open(encoding="utf-8", newline="") as file:
        return [
            Example(f"development-{index:03}", row["text"], (),
                    tuple(filter(None, row["concerns"].split(";"))), None)
            for index, row in enumerate(csv.DictReader(file, delimiter="|"), 1)
        ]


def evaluate(rows):
    expected = {(index, label) for index, row in enumerate(rows) for label in row.concerns
                if label in FINANCIAL_CATEGORIES}
    predictions = {name: set() for name in METHODS}
    structure = {"obligations": 0, **dict.fromkeys(FIELDS, 0)}
    for index, row in enumerate(rows):
        prior, _ = scan_concerns(row.text)
        current, _, obligations = scan_offer_concerns(row.text)
        prior_other = {finding.category for finding in prior} - FINANCIAL_CATEGORIES
        current_other = {finding.category for finding in current} - FINANCIAL_CATEGORIES
        if prior_other != current_other:
            raise ValueError(f"Unexpected non-financial concern change on {row.id}")
        for name, findings in zip(METHODS, (prior, current), strict=True):
            for finding in findings:
                if finding.category in FINANCIAL_CATEGORIES:
                    predictions[name].add((index, finding.category))
        for obligation in obligations:
            structure["obligations"] += 1
            for field in ("evidence", *FIELDS):
                evidence = getattr(obligation, field)
                if evidence is None:
                    continue
                if row.text[evidence.start:evidence.end] != evidence.text:
                    raise ValueError(f"Non-exact {field} evidence on {row.id}")
                if field != "evidence":
                    structure[field] += 1

    def examples(items):
        return [{"id": rows[index].id, "category": category, "text": rows[index].text,
                 "source_url": rows[index].source_url} for index, category in sorted(items)]

    result = {
        "documents": len(rows), "positive_documents": len({index for index, _ in expected}),
        "negative_documents": len(rows) - len({index for index, _ in expected}),
        "structured_field_presence": structure,
    }
    for name, observed in predictions.items():
        tp, fp, fn = expected & observed, observed - expected, expected - observed
        result[name] = {
            **metrics(len(tp), len(fp), len(fn)),
            "false_positive_examples": examples(fp),
            "missed_examples": examples(fn),
            "per_category": {
                category: metrics(
                    sum(label == category for _, label in tp), sum(label == category for _, label in fp),
                    sum(label == category for _, label in fn),
                )
                for category in sorted(FINANCIAL_CATEGORIES)
            },
        }
    return result


def benchmark(development):
    doc = "\n".join(row.text for row in development)
    scans = {"phase5c": scan_concerns, "phase5d": scan_offer_concerns}
    durations = {name: [] for name in scans}
    for index in range(61):
        for name, scan in scans.items():
            started = perf_counter()
            scan(doc)
            elapsed = (perf_counter() - started) * 1000
            if index:
                durations[name].append(elapsed)
    return {
        "platform": platform.platform(), "logical_cpus": psutil.cpu_count(),
        "scope": "Warm contextual detector stage on one synthetic document. OCR, topic inference and HTTP excluded.",
        "clauses": len(development), "characters": len(doc), "measured_runs_per_detector": 60,
        "measurements": {
            name: {"p50_ms": round(float(np.percentile(values, 50)), 3),
                   "p95_ms": round(float(np.percentile(values, 95)), 3)}
            for name, values in durations.items()
        },
    }


def run(metrics_file: Path):
    development = development_data()
    independent = public_split(HOLDOUT, HOLDOUT_HASH, "financial-holdout")
    regressions = {name: read_split(name) for name in ("test", "independent", "generalisation")}
    regressions["phase5c_first_holdout"] = public_split(FIRST_HOLDOUT, FIRST_HOLDOUT_HASH, "phase5c-first")
    regressions["phase5c_final_holdout"] = public_split(PHASE5C_HOLDOUT, PHASE5C_HOLDOUT_HASH, "phase5c-final")
    regressions["phase5d_first_holdout"] = public_split(FIRST_FINANCIAL_HOLDOUT, FIRST_FINANCIAL_HASH, "phase5d-first")
    similarity = verify_splits({"development": development, **regressions, "final_holdout": independent})
    result = {
        "unit": "Each financial penalty or employment bond category per example. Manual-review suggestions are excluded.",
        "holdout_sha256": HOLDOUT_HASH, "holdout_source_urls": len({row.source_url for row in independent}),
        "first_holdout_sha256": FIRST_FINANCIAL_HASH,
        "development_sha256": sha256(DEVELOPMENT), "cross_split_similarity": similarity,
        "development": evaluate(development),
        "regressions": {name: evaluate(rows) for name, rows in regressions.items()},
        "independent_holdout": evaluate(independent), "latency": benchmark(development),
    }
    report = json.loads(metrics_file.read_text(encoding="utf-8"))
    previous = report.get("financial_obligations", {})
    if previous.get("holdout_sha256") == FIRST_FINANCIAL_HASH:
        result["first_holdout_initial_results"] = previous["independent_holdout"]
    elif "first_holdout_initial_results" in previous:
        result["first_holdout_initial_results"] = previous["first_holdout_initial_results"]
    report["financial_obligations"] = result
    staged = metrics_file.with_suffix(".tmp")
    staged.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    staged.replace(metrics_file)
    printable = ("true_positives", "false_positives", "missed", "precision", "recall", "f1")
    print(json.dumps({
        name: {method: {key: split[method][key] for key in printable} for method in METHODS}
        for name, split in {"development": result["development"], **result["regressions"],
                            "independent_holdout": result["independent_holdout"]}.items()
    } | {"latency": result["latency"]}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--metrics", type=Path, default=ROOT / "evaluation.json")
    args = parser.parse_args()
    run(args.metrics)
