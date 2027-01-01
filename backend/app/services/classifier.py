import logging
from pathlib import Path
from threading import BoundedSemaphore
from time import perf_counter
from typing import Protocol

from ..models.analysis import (
    AnalysisReport,
    ClassifiedClause,
    ClauseClassification,
    PageSpan,
)
from .analysis import extract_details, passages
from .clauses import LABELS, MAX_CLASSIFIED_CLAUSES, segment_clauses
from .comparison import extract_comparison_terms
from .concern_model import ConcernClassifier, review_candidates
from .financial_obligations import scan_offer_concerns

logger = logging.getLogger(__name__)
SCHEMA_VERSION = 2
SEMANTIC_WEIGHT = 0.65
CLASSIFICATION_SLOTS = BoundedSemaphore(2)


def accepted_labels(scores, threshold: float, clause_floor: float):
    return (scores >= threshold) & (scores.max(axis=1, keepdims=True) >= clause_floor)


class Classifier(Protocol):
    name: str

    def classify(self, texts: list[str]) -> list[list[str]]: ...


class MiniLMEncoder:
    """Run the official ONNX model with the model card's masked mean pooling."""

    def __init__(self, assets: Path):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        self.tokenizer = Tokenizer.from_file(str(assets / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=256)
        self.tokenizer.enable_padding(pad_id=0, pad_token="[PAD]")
        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(
            str(assets / "onnx" / "model.onnx"), sess_options=options, providers=["CPUExecutionProvider"]
        )
        self.inputs = {item.name for item in self.session.get_inputs()}

    def encode(self, texts: list[str]):
        import numpy as np

        batches = []
        for start in range(0, len(texts), 16):
            encoded = self.tokenizer.encode_batch(texts[start:start + 16])
            mask = np.asarray([item.attention_mask for item in encoded], dtype=np.int64)
            inputs = {
                "input_ids": np.asarray([item.ids for item in encoded], dtype=np.int64),
                "attention_mask": mask,
                "token_type_ids": np.asarray([item.type_ids for item in encoded], dtype=np.int64),
            }
            hidden = self.session.run(None, {key: value for key, value in inputs.items() if key in self.inputs})[0]
            weights = mask[..., None]
            pooled = (hidden * weights).sum(axis=1) / np.maximum(weights.sum(axis=1), 1)
            normalized = pooled / np.maximum(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-12)
            batches.append(normalized.astype(np.float32))
        return np.concatenate(batches, axis=0)


class LocalClassifier:
    def __init__(self, artifact: Path, assets: Path, encoder: MiniLMEncoder | None = None):
        from joblib import load

        bundle = load(artifact)
        threshold = bundle["threshold"]
        clause_floor = bundle["clause_floor"] if bundle["schema"] == SCHEMA_VERSION else threshold
        if (
            bundle["schema"] not in (1, SCHEMA_VERSION) or tuple(bundle["labels"]) != LABELS
            or bundle["kind"] not in ("tfidf", "minilm", "hybrid")
            or not 0 < threshold <= clause_floor <= 1
            or (bundle["kind"] == "hybrid" and bundle.get("lexical_classifier") is None)
        ):
            raise ValueError("Unsupported clause classifier artifact")

        self.model = bundle["classifier"]
        self.threshold = threshold
        self.clause_floor = clause_floor
        self.name = bundle["kind"]
        self.lexical_model = bundle.get("lexical_classifier")
        self.encoder = (encoder or MiniLMEncoder(assets)) if self.name in ("minilm", "hybrid") else None

    def scores(self, texts: list[str]):
        features = self.encoder.encode(texts) if self.encoder else texts
        scores = self.model.predict_proba(features)
        if self.lexical_model is not None:
            scores = SEMANTIC_WEIGHT * scores + (1 - SEMANTIC_WEIGHT) * self.lexical_model.predict_proba(texts)
        return scores

    def classify(self, texts: list[str]) -> list[list[str]]:
        if not texts:
            return []
        return [
            [label for label, accepted in zip(LABELS, row, strict=True) if accepted]
            for row in accepted_labels(self.scores(texts), self.threshold, self.clause_floor)
        ]


def load_classifier(artifact: Path, assets: Path) -> LocalClassifier | None:
    try:
        model = LocalClassifier(artifact, assets)
        # Check artifact and runtime compatibility before serving a document.
        model.classify(["The synthetic fixture starts Monday."])
        return model
    except Exception:
        logger.warning("Local clause classification unavailable. Deterministic analysis remains active.")
        return None


def analyse_document(
    text: str, pages: list[PageSpan], classifier: Classifier | None,
    concern_model: ConcernClassifier | None = None,
) -> AnalysisReport:
    findings, candidates, obligations = scan_offer_concerns(text)
    sentences = passages(text)
    details = extract_details(text, sentences)
    report = AnalysisReport(
        details=details, concerns=findings, financial_obligations=obligations,
        comparison_terms=extract_comparison_terms(sentences, details),
        fallback_reason="model_unavailable" if classifier is None else None,
    )
    if not (classifier or (concern_model and candidates)):
        return report
    # A brief wait makes ordinary bursts more likely to get topic classification.
    if not CLASSIFICATION_SLOTS.acquire(timeout=0.4):
        report.fallback_reason = "model_busy"
        return report

    try:
        if concern_model and candidates:
            try:
                report.concerns.extend(review_candidates(candidates, concern_model))
                report.concerns.sort(key=lambda item: (item.evidence.start, item.category))
            except Exception:
                logger.warning("Local concern model failed. Returning contextual rule findings.")
        if classifier is None:
            return report
        selected = []
        total = 0
        for clause in segment_clauses(text, pages):
            total += 1
            if total <= MAX_CLASSIFIED_CLAUSES:
                selected.append(clause)
        # Repeated clauses in one document share one inference. Nothing is cached
        # across requests or users, so private text does not outlive the call.
        unique_texts = list(dict.fromkeys(clause.text for clause in selected))
        started = perf_counter()
        labels_by_text = dict(zip(unique_texts, classifier.classify(unique_texts), strict=True))
        report.model_inference_ms = round((perf_counter() - started) * 1000, 3)
        predictions = [labels_by_text[clause.text] for clause in selected]
        classification = ClauseClassification(
            model=classifier.name,
            total_clauses=total,
            clauses=[
                ClassifiedClause(evidence=clause, labels=labels)
                for clause, labels in zip(selected, predictions, strict=True)
            ],
        )
        report.clause_classification = classification
        report.classification_status = "model"
        report.fallback_reason = None
    except Exception:
        # Do not include classifier exceptions or their document inputs in logs.
        logger.warning("Local clause classification failed. Returning deterministic analysis.")
        report.fallback_reason = "model_error"
    finally:
        CLASSIFICATION_SLOTS.release()
    return report
