"""Fit and calibrate the concern scorer using only the separate development data."""
import argparse
import csv
import json
from pathlib import Path

from joblib import dump
from sklearn.linear_model import LogisticRegression

from app.services.classifier import MiniLMEncoder
from app.services.concern_model import SCHEMA
from app.services.concerns import TEMPLATES, scan_concerns
from .dataset import ROOT, sha256

DEVELOPMENT = ROOT / "data" / "synthetic" / "concern_development.psv"
ARTIFACT = ROOT / "artifacts" / "concern.joblib"


def read_development():
    with DEVELOPMENT.open(encoding="utf-8", newline="") as data:
        rows = list(csv.DictReader(data, delimiter="|"))
    if any(row["split"] not in {"train", "validation"} or set(row["category"].split(";")) - {*TEMPLATES, ""}
           for row in rows):
        raise ValueError("Invalid concern development row")
    return ([row for row in rows if row["split"] == name] for name in ("train", "validation"))


def choose_threshold(rows, scores):
    trials = []
    for step in range(10, 20):
        threshold = step / 20
        tp = fp = 0
        for row, score in zip(rows, scores, strict=True):
            _, candidates = scan_concerns(row["text"])
            for category in {label for _, label in candidates} if score >= threshold else ():
                if category in row["category"].split(";"):
                    tp += 1
                else:
                    fp += 1
        precision = tp / max(tp + fp, 1)
        if tp >= 2 and precision >= 0.80:
            trials.append((tp, -fp, threshold))
    if not trials:
        return None, {"additional_true_positives": 0, "additional_false_positives": 0}
    tp, negative_fp, threshold = max(trials)
    return threshold, {"additional_true_positives": tp, "additional_false_positives": -negative_fp}


def train(assets: Path, artifact: Path):
    training, validation = read_development()
    encoder = MiniLMEncoder(assets)
    model = LogisticRegression(alpha=0.2, max_iter=400, class_weight="balanced", random_state=17)
    model.fit(encoder.encode([row["text"] for row in training]), [bool(row["category"]) for row in training])
    scores = model.predict_proba(encoder.encode([row["text"] for row in validation]))[:, 1]
    threshold, calibration = choose_threshold(validation, scores)
    metadata = {
        "training": len(training), "training_positive": sum(bool(row["category"]) for row in training),
        "validation": len(validation), "validation_positive": sum(bool(row["category"]) for row in validation),
        "development_sha256": sha256(DEVELOPMENT), "threshold": threshold,
        "validation_calibration": calibration,
    }
    if threshold is None:
        raise ValueError("Concern model failed the validation gate. Contextual rules can run independently.")
    artifact.parent.mkdir(parents=True, exist_ok=True)
    staged = artifact.with_suffix(".tmp")
    dump({"schema": SCHEMA, "classifier": model, "threshold": threshold, "development": metadata}, staged, compress=3)
    staged.replace(artifact)
    print(json.dumps(metadata, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assets", type=Path, default=ROOT / "assets" / "minilm")
    parser.add_argument("--artifact", type=Path, default=ARTIFACT)
    options = parser.parse_args()
    train(options.assets, options.artifact)
