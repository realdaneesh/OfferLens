import argparse
import json
import platform
import shutil
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

import numpy as np
from joblib import dump
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, f1_score
from sklearn.multiclass import OneVsRestClassifier
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.preprocessing import MultiLabelBinarizer

from app.services.analysis import analyse_text
from app.services.classifier import (
    SCHEMA_VERSION, SEMANTIC_WEIGHT, LocalClassifier, MiniLMEncoder, accepted_labels,
)
from app.services.clauses import LABELS, segment_clauses
from app.services.concern_review import review_concerns
from app.models.analysis import ClassifiedClause
from .dataset import ROOT, SPLITS, Example, read_split, sha256, verify_splits
from .rules_baseline import classify_rules

RANDOM_SEED = 17
P95_BUDGET_MS = 250
MAX_RSS_MIB = 350
QUALITY_TOLERANCE = 0.04
MIN_PRECISION = 0.82
MIN_POSITIVE_COVERAGE = 0.70
CANDIDATES = ("tfidf", "minilm", "hybrid")


def texts(rows: list[Example]) -> list[str]:
    return [row.text for row in rows]


def targets(rows: list[Example], labels: MultiLabelBinarizer):
    return labels.transform([row.labels for row in rows])


def fit_models(train: list[Example], validation: list[Example], assets: Path, output: Path, labels: MultiLabelBinarizer):
    train_y = targets(train, labels)
    validation_y = targets(validation, labels)
    word_character = Pipeline([
        ("features", FeatureUnion([
            ("words", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, strip_accents="unicode")),
            ("characters", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)),
        ])),
        ("classifier", logistic()),
    ])
    encoder = MiniLMEncoder(assets)
    train_text = texts(train)
    validation_text = texts(validation)
    word_character.fit(train_text, train_y)
    semantic = logistic().fit(encoder.encode(train_text), train_y)
    lexical_scores = word_character.predict_proba(validation_text)
    semantic_scores = semantic.predict_proba(encoder.encode(validation_text))
    hybrid_scores = SEMANTIC_WEIGHT * semantic_scores + (1 - SEMANTIC_WEIGHT) * lexical_scores
    for name, model, scores in zip(
        CANDIDATES, (word_character, semantic, semantic), (lexical_scores, semantic_scores, hybrid_scores), strict=True,
    ):
        threshold, floor = tune_abstention(validation_y, scores)
        dump({
            "schema": SCHEMA_VERSION, "kind": name, "labels": LABELS,
            "classifier": model, "threshold": threshold, "clause_floor": floor,
            "lexical_classifier": word_character if name == "hybrid" else None,
        }, output / f"{name}.joblib", compress=3)


def tune_abstention(expected, scores) -> tuple[float, float]:
    positive = expected.any(axis=1)
    trials = []
    for step in range(10, 31):
        threshold = step / 40
        for offset in (0, 0.05, 0.10, 0.15):
            floor = round(threshold + offset, 3)
            observed = accepted_labels(scores, threshold, floor)
            tp = int((expected & observed).sum())
            precision = tp / max(1, int(observed.sum()))
            recall = tp / max(1, int(expected.sum()))
            coverage = float(observed[positive].any(axis=1).mean())
            macro_f1 = f1_score(expected, observed, average="macro", zero_division=0)
            f_half = 1.25 * precision * recall / max(1e-12, 0.25 * precision + recall)
            meets_targets = precision >= MIN_PRECISION and coverage >= MIN_POSITIVE_COVERAGE
            trials.append((meets_targets, macro_f1 if meets_targets else f_half, coverage, floor, threshold))
    _, _, _, floor, threshold = max(trials)
    return threshold, floor


def logistic():
    return OneVsRestClassifier(LogisticRegression(
        alpha=0.125, max_iter=600, solver="lbfgs", class_weight="balanced", random_state=RANDOM_SEED,
    ), n_jobs=1)


def measurements(rows: list[Example], predictions: list[list[str]], labels: MultiLabelBinarizer) -> dict:
    expected = targets(rows, labels)
    observed = labels.transform(predictions)
    report = classification_report(expected, observed, target_names=list(LABELS), output_dict=True, zero_division=0)
    report["unclassified_count"] = sum(not prediction for prediction in predictions)
    covered = observed.any(axis=1)
    has_topic = expected.any(axis=1)
    report["coverage"] = float(covered.mean())
    report["positive_coverage"] = float(covered[has_topic].mean()) if has_topic.any() else None
    report["unlabelled_acceptance"] = float(covered[~has_topic].mean()) if (~has_topic).any() else None
    supported = [report[label]["f1-score"] for label in LABELS if report[label]["support"]]
    report["supported_macro_f1"] = sum(supported) / len(supported) if supported else None
    report["false_positive_labels"] = int(np.count_nonzero((observed == 1) & (expected == 0)))
    report["missed_labels"] = int(np.count_nonzero((observed == 0) & (expected == 1)))
    report["errors"] = [
        {"id": row.id, "text": row.text, "source_url": row.source_url,
         "false_positive": sorted(set(prediction) - set(row.labels)),
         "missed": sorted(set(row.labels) - set(prediction))}
        for row, prediction in zip(rows, predictions, strict=True)
        if set(row.labels) != set(prediction)
    ]
    return report


def risk_evaluation(rows: list[Example], classifier: LocalClassifier | None = None) -> dict:
    tp = 0
    false_positives = []
    missed = []
    for row in rows:
        expected = set(row.concerns)
        findings = analyse_text(row.text).concerns
        if classifier is not None:
            clauses = list(segment_clauses(row.text, []))
            labels = classifier.classify([clause.text for clause in clauses])
            findings = review_concerns(findings, [
                ClassifiedClause(evidence=clause, labels=topics)
                for clause, topics in zip(clauses, labels, strict=True)
            ])
        observed = {finding.category for finding in findings}
        tp += len(expected & observed)
        for category in sorted(observed - expected):
            false_positives.append({"id": row.id, "category": category, "text": row.text})
        for category in sorted(expected - observed):
            missed.append({"id": row.id, "category": category, "text": row.text})
    precision = tp / max(1, tp + len(false_positives))
    recall = tp / max(1, tp + len(missed))
    return {
        "true_positives": tp, "false_positive_count": len(false_positives), "missed_count": len(missed),
        "precision": precision, "recall": recall,
        "f1": 2 * precision * recall / (precision + recall) if precision + recall else 0,
        "false_positives": false_positives, "missed": missed,
    }


def choose(validation: dict, performance: dict) -> str:
    eligible = [
        name for name in CANDIDATES
        if performance[name]["p95_ms"] <= P95_BUDGET_MS and performance[name]["peak_rss_mib"] <= MAX_RSS_MIB
    ]
    if not eligible:
        return "tfidf"
    best = max(validation[name]["macro avg"]["f1-score"] for name in eligible)
    competitive = [name for name in eligible if best - validation[name]["macro avg"]["f1-score"] <= QUALITY_TOLERANCE]
    return min(competitive, key=lambda name: (performance[name]["p95_ms"], performance[name]["peak_rss_mib"]))


def run(assets: Path, output: Path, metrics_file: Path, evaluate_only: bool) -> None:
    splits = {name: read_split(name) for name in ("train", "validation")}
    labels = MultiLabelBinarizer(classes=LABELS)
    labels.fit([])
    output.mkdir(parents=True, exist_ok=True)
    if not evaluate_only:
        fit_models(splits["train"], splits["validation"], assets, output, labels)

    methods = ("rules", *CANDIDATES)
    performance = {
        name: json.loads(subprocess.check_output([
            sys.executable, "-m", "ml.benchmark", name, str(output / f"{name}.joblib"), str(assets)
        ], text=True))
        for name in methods
    }
    encoder = MiniLMEncoder(assets)
    models = {name: LocalClassifier(output / f"{name}.joblib", assets, encoder) for name in CANDIDATES}
    predictors = {"rules": classify_rules, **{name: model.classify for name, model in models.items()}}
    validation = {
        name: measurements(splits["validation"], predict(texts(splits["validation"])), labels)
        for name, predict in predictors.items()
    }
    selected = choose(validation, performance)
    splits.update({name: read_split(name) for name in SPLITS if name not in splits})
    split_check = verify_splits(splits)
    holdouts = {"test": "test", "independent_challenge": "independent", "generalisation": "generalisation"}
    selected_path = output / "selected.joblib"
    staged_path = output / "selected.joblib.tmp"
    shutil.copyfile(output / f"{selected}.joblib", staged_path)
    staged_path.replace(selected_path)

    metrics = {
        "selected": selected, "selected_artifact_sha256": sha256(selected_path), "selection": {
            "p95_budget_ms": P95_BUDGET_MS, "absolute_peak_rss_budget_mib": MAX_RSS_MIB,
            "validation_macro_f1_tolerance": QUALITY_TOLERANCE,
            "abstention_min_micro_precision": MIN_PRECISION,
            "abstention_min_labelled_clause_coverage": MIN_POSITIVE_COVERAGE,
            "abstention_fallback_objective": "micro F0.5",
            "hybrid_semantic_weight": SEMANTIC_WEIGHT,
        },
        "environment": {
            "platform": platform.platform(), "python": platform.python_version(),
            "packages": {name: version(name) for name in ("numpy", "scikit-learn", "onnxruntime", "tokenizers", "joblib", "psutil")},
        },
        "datasets": {
            name: {"examples": len(rows), "files": {path.name: sha256(path) for path in SPLITS[name]}}
            for name, rows in splits.items()
        },
        "split_check": split_check,
        "thresholds": {
            name: {
                "label": model.threshold, "clause": model.clause_floor,
                "validation_targets_met": (
                    validation[name]["micro avg"]["precision"] >= MIN_PRECISION
                    and validation[name]["positive_coverage"] >= MIN_POSITIVE_COVERAGE
                ),
            }
            for name, model in models.items()
        },
        "cpu_benchmark": performance,
        "validation": validation,
        **{
            report_key: {
                name: measurements(splits[split], predict(texts(splits[split])), labels)
                for name, predict in predictors.items()
            }
            for report_key, split in holdouts.items()
        },
        "concerns": {
            "method": "Concerns are counted per clause/category. Hybrid adds a payment context check and requires explicit wording for new findings.",
            **{
                f"{kind}_{report_key}": risk_evaluation(splits[split], model)
                for report_key, split in holdouts.items()
                for kind, model in (("legacy", None), ("hybrid", models[selected]))
            },
        },
    }
    metrics_file.parent.mkdir(parents=True, exist_ok=True)
    metrics_file.write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "selected": selected, "counts": {name: len(values) for name, values in splits.items()},
        "test_macro_f1": {name: values["macro avg"]["f1-score"] for name, values in metrics["test"].items()},
        "benchmark": performance,
    }, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Train and evaluate local clause classifiers.")
    parser.add_argument("--assets", type=Path, default=ROOT / "assets" / "minilm")
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts")
    parser.add_argument("--metrics", type=Path, default=ROOT / "evaluation.json")
    parser.add_argument("--evaluate-only", action="store_true", help="Reuse the trained candidate artifacts.")
    options = parser.parse_args()
    run(options.assets, options.output, options.metrics, options.evaluate_only)
