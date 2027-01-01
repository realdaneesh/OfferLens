"""Compare Phase 5B, contextual rules and the gated concern model."""
import argparse
import csv
import json
from pathlib import Path
from time import perf_counter

import numpy as np
import psutil
from joblib import load

from app.models.analysis import ClassifiedClause
from app.services.analysis import RULES, analyse_text, passages
from app.services.classifier import LocalClassifier, MiniLMEncoder
from app.services.clauses import segment_clauses
from app.services.concern_model import ConcernClassifier, review_candidates
from app.services.concern_review import review_concerns
from app.services.concerns import TEMPLATES, scan_concerns
from .dataset import ROOT, Example, read_split, sha256, verify_splits
from .train_concerns import ARTIFACT, read_development

FIRST_HOLDOUT = ROOT / "data" / "independent" / "concern_holdout.psv"
FIRST_HOLDOUT_HASH = "1c8282c8931d30062f7984bb058a61fd4790faf1b655ee752eb935faaadc8bdd"
HOLDOUT = ROOT / "data" / "independent" / "concern_final_holdout.psv"
HOLDOUT_HASH = "745721dfad9d5718a5773100c5fc6e3d2ec85a38ea01be31e06bea451508e9c4"
METHODS = ("phase5b", "contextual_rules", "contextual_hybrid")


def public_split(path: Path, expected_hash: str, name: str):
    if sha256(path) != expected_hash:
        raise ValueError(f"The Phase 5C {name} file changed.")
    with path.open(encoding="utf-8", newline="") as file:
        return [
            Example(f"{name}-{index:03}", row["text"], (),
                    tuple(filter(None, row["concerns"].split(";"))), row["source_url"])
            for index, row in enumerate(csv.DictReader(file, delimiter="|"), 1)
        ]


def legacy(row, topics):
    clauses = list(segment_clauses(row.text, []))
    if not clauses:
        return analyse_text(row.text).concerns
    labels = topics.classify([clause.text for clause in clauses])
    return review_concerns(analyse_text(row.text).concerns, [
        ClassifiedClause(evidence=clause, labels=topic)
        for clause, topic in zip(clauses, labels, strict=True)
    ])


def metrics(tp, fp, fn):
    return {
        "true_positives": tp, "false_positives": fp, "missed": fn,
        "expected": tp + fn, "returned": tp + fp,
        "precision": tp / (tp + fp) if tp + fp else None,
        "recall": tp / (tp + fn) if tp + fn else None,
        "f1": 2 * tp / (2 * tp + fp + fn) if tp + fp + fn else None,
    }


def evaluate(rows, topics, concern_model):
    gold = {(index, category) for index, row in enumerate(rows) for category in row.concerns}
    predicted = {name: set() for name in METHODS}
    review_flags = {name: 0 for name in METHODS}
    for index, row in enumerate(rows):
        rules, candidates = scan_concerns(row.text)
        additions = review_candidates(candidates, concern_model) if candidates else []
        predictions = dict(zip(METHODS, (legacy(row, topics), rules, rules + additions), strict=True))
        for name, matches in predictions.items():
            for finding in matches:
                predicted[name].add((index, finding.category))
                review_flags[name] += int(finding.requires_review)
                for passage in (finding.evidence, finding.related_evidence):
                    if passage and row.text[passage.start:passage.end] != passage.text:
                        raise ValueError(f"Non-exact evidence in {row.id}")

    def examples(items):
        return [{"id": rows[index].id, "text": rows[index].text, "source_url": rows[index].source_url,
                 "category": category} for index, category in sorted(items)]

    result = {
        "documents": len(rows), "positive_documents": sum(bool(row.concerns) for row in rows),
        "negative_documents": sum(not row.concerns for row in rows),
    }
    for name, observed in predicted.items():
        tp, fp, fn = gold & observed, observed - gold, gold - observed
        result[name] = {
            **metrics(len(tp), len(fp), len(fn)), "review_flags": review_flags[name],
            "false_positive_examples": examples(fp), "missed_examples": examples(fn),
            "per_category": {
                category: metrics(
                    sum(label == category for _, label in tp), sum(label == category for _, label in fp),
                    sum(label == category for _, label in fn),
                )
                for category in TEMPLATES
            },
        }
    extra = predicted["contextual_hybrid"] - predicted["contextual_rules"]
    result["semantic_additions"] = {
        "true_positives": examples(extra & gold), "false_positives": examples(extra - gold),
    }
    return result


def legacy_audit(rows):
    patterns = {name: expression for name, expression, _, _ in RULES}
    return [{
        "id": row.id, "concerns": row.concerns, "sentence_count": len(passages(row.text)),
        "topic_clause_count": len(list(segment_clauses(row.text, []))),
        "exact_sentence_span": len(passages(row.text)) == 1 and passages(row.text)[0].text == row.text,
        "legacy_category_expression_matches": {name: bool(patterns[name].search(row.text)) for name in row.concerns},
    } for row in rows if row.concerns]


def timing(rows, concern_model, process, before_mib):
    text = "\n".join(row["text"] for row in rows[:20])
    # Include some context-gated candidates in the warm document.
    _, candidates = scan_concerns(text)
    if not candidates:
        raise ValueError("Expected ambiguous passages in the performance fixture.")
    timings = {"contextual_rules": [], "contextual_hybrid": []}
    for index in range(25):
        start = perf_counter()
        found, candidates = scan_concerns(text)
        latency_rules = 1000 * (perf_counter() - start)
        review_candidates(candidates, concern_model)
        if index:
            timings["contextual_rules"].append(latency_rules)
            timings["contextual_hybrid"].append(1000 * (perf_counter() - start))
    return {
        "fixture": "first 20 synthetic training clauses", "iterations": 24,
        "gated_candidates": len(candidates), "topic_classifier_shared_encoder": True,
        "rss_before_concern_model_mib": round(before_mib, 2),
        "rss_after_warm_runs_mib": round(process.memory_info().rss / 2**20, 2),
        "p95_ms": {method: round(float(np.percentile(values, 95)), 2) for method, values in timings.items()},
    }


def run(metrics_file: Path, artifact: Path):
    report = json.loads(metrics_file.read_text(encoding="utf-8"))
    topics_path = ROOT / "artifacts" / "selected.joblib"
    if sha256(topics_path) != report["selected_artifact_sha256"]:
        raise ValueError("The deployed topic artifact differs from the Phase 5B report.")
    encoder = MiniLMEncoder(ROOT / "assets" / "minilm")
    topics = LocalClassifier(topics_path, ROOT / "assets" / "minilm", encoder)
    process = psutil.Process()
    before_mib = process.memory_info().rss / 2**20
    model = ConcernClassifier(artifact, encoder)
    training, validation = read_development()
    calibration = load(artifact)["development"]
    prior = {name: read_split(name) for name in ("test", "independent", "generalisation")}
    splits = {
        name: [Example(f"{name}-{idx:03}", row["text"], (), tuple(filter(None, row["category"].split(";"))), None)
               for idx, row in enumerate(rows, 1)]
        for name, rows in (("development_train", training), ("development_validation", validation))
    }
    prior["first_phase5c_holdout"] = public_split(FIRST_HOLDOUT, FIRST_HOLDOUT_HASH, "first-holdout")
    source_holdout = public_split(HOLDOUT, HOLDOUT_HASH, "final-holdout")
    duplicate_check = verify_splits({**splits, **prior, "holdout": source_holdout})
    result = {
        "unit": "One concern category per example; paired evidence is one concern. Undefined precision/recall is null.",
        "development": calibration, "model_sha256": sha256(artifact), "holdout_sha256": HOLDOUT_HASH,
        "first_phase5c_holdout_sha256": FIRST_HOLDOUT_HASH,
        "holdout_sources": len({row.source_url for row in source_holdout}),
        "cross_split_writing_check": duplicate_check, "phase5b_failure_audit": legacy_audit(prior["generalisation"]),
        "development_validation": evaluate(splits["development_validation"], topics, model),
        "regressions": {name: evaluate(rows, topics, model) for name, rows in prior.items()},
        "independent_holdout": evaluate(source_holdout, topics, model),
        "local_latency": timing(training, model, process, before_mib),
    }
    previous = report.get("contextual_concerns", {})
    if previous.get("holdout_sha256") == FIRST_HOLDOUT_HASH:
        result["first_phase5c_holdout_initial_results"] = previous["independent_holdout"]
    elif "first_phase5c_holdout_initial_results" in previous:
        result["first_phase5c_holdout_initial_results"] = previous["first_phase5c_holdout_initial_results"]
    report["contextual_concerns"] = result
    staged = metrics_file.with_suffix(".tmp")
    staged.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    staged.replace(metrics_file)
    print(json.dumps({
        "calibration": calibration,
        "metrics": {
            name: {method: {key: split[method][key] for key in ("true_positives", "false_positives", "missed", "f1")}
                   for method in METHODS}
            for name, split in {"validation": result["development_validation"], **result["regressions"],
                                "holdout": result["independent_holdout"]}.items()
        },
        "local_latency": result["local_latency"],
    }, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--metrics", type=Path, default=ROOT / "evaluation.json")
    parser.add_argument("--artifact", type=Path, default=ARTIFACT)
    args = parser.parse_args()
    run(args.metrics, args.artifact)
