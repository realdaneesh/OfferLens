import csv
import hashlib
import re
from dataclasses import dataclass
from difflib import SequenceMatcher
from itertools import combinations
from pathlib import Path

from app.services.clauses import LABELS

ROOT = Path(__file__).resolve().parent
SYNTHETIC = ROOT / "data" / "synthetic"
INDEPENDENT = ROOT / "data" / "independent"
SPLITS = {
    "train": (SYNTHETIC / "train.psv", SYNTHETIC / "train_generalisation.psv"),
    "validation": (SYNTHETIC / "validation.psv", SYNTHETIC / "validation_generalisation.psv"),
    "test": (SYNTHETIC / "test.psv",),
    "independent": (INDEPENDENT / "challenge.psv",),
    "generalisation": (INDEPENDENT / "generalisation.psv",),
}
FROZEN_CHALLENGE_SHA256 = "5f0feb47546a989c165ef3591747a5ea8d0462065231a7f160ffdc35666b4e44"


@dataclass(frozen=True)
class Example:
    id: str
    text: str
    labels: tuple[str, ...]
    concerns: tuple[str, ...]
    source_url: str | None


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_split(name: str) -> list[Example]:
    if name == "independent" and sha256(SPLITS[name][0]) != FROZEN_CHALLENGE_SHA256:
        raise ValueError("The frozen Phase 5 independent challenge file changed.")
    rows = []
    for path in SPLITS[name]:
        with path.open(encoding="utf-8", newline="") as file:
            for row in csv.DictReader(file, delimiter="|"):
                rows.append(Example(
                    id=f"{name}-{len(rows) + 1:03d}", text=row["text"].strip(),
                    labels=tuple(filter(None, row["labels"].split(","))),
                    concerns=tuple(filter(None, row["concerns"].split(";"))),
                    source_url=row.get("source_url") or None,
                ))
    if not rows or any(not row.text or set(row.labels).difference(LABELS) for row in rows):
        raise ValueError(f"Empty or invalid labels in split {name}")
    if any(bool(row.source_url) != (name in {"independent", "generalisation"}) for row in rows):
        raise ValueError(f"Inconsistent provenance in split {name}")
    return rows


def normalise(text: str) -> str:
    return " ".join(re.findall(r"\w+", re.sub(r"\d+", "number", text.casefold())))


def verify_splits(splits: dict[str, list[Example]]) -> dict:
    """Reject closely repeated wording after removing format and amount differences."""
    fingerprints = {name: [(row.id, normalise(row.text)) for row in rows] for name, rows in splits.items()}
    max_ratio = 0.0
    for (left_name, left), (right_name, right) in combinations(fingerprints.items(), 2):
        for a_id, a in left:
            for b_id, b in right:
                matcher = SequenceMatcher(None, a, b, autojunk=False)
                if matcher.real_quick_ratio() <= max_ratio or matcher.quick_ratio() <= max_ratio:
                    continue
                ratio = matcher.ratio()
                max_ratio = max(max_ratio, ratio)
                if ratio >= 0.83:
                    raise ValueError(f"Near-duplicate across {left_name}/{right_name}: {a_id} and {b_id}")
    return {"max_cross_split_similarity": round(max_ratio, 4), "reject_at": 0.83}
