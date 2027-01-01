"""Optional local scoring for candidates already grounded in contextual rules."""
import logging
from pathlib import Path
from typing import Protocol

from ..models.analysis import Concern, Passage
from .concerns import make_concern

logger = logging.getLogger(__name__)
SCHEMA = 1
MAX_REVIEW_PASSAGES = 12


class Encoder(Protocol):
    def encode(self, texts: list[str]): ...


class ConcernClassifier:
    def __init__(self, artifact: Path, encoder: Encoder):
        from joblib import load

        data = load(artifact)
        if data["schema"] != SCHEMA or not 0 < data["threshold"] <= 1:
            raise ValueError("Unsupported concern model artifact")
        self.model = data["classifier"]
        self.threshold = data["threshold"]
        self.encoder = encoder

    def scores(self, texts: list[str]):
        return self.model.predict_proba(self.encoder.encode(texts))[:, 1]


def load_concern_classifier(artifact: Path, assets: Path, encoder: Encoder | None) -> ConcernClassifier | None:
    from .classifier import MiniLMEncoder

    if not artifact.is_file():
        return None
    try:
        model = ConcernClassifier(artifact, encoder if encoder is not None else MiniLMEncoder(assets))
        model.scores(["Standard synthetic notice."])
        return model
    except Exception:
        logger.warning("Local concern model unavailable. Contextual rules remain active.")
        return None


def review_candidates(candidates: list[tuple[Passage, str]], model: ConcernClassifier) -> list[Concern]:
    # A passage can support multiple contextual categories. Score the original
    # wording once and retain each distinct category and exact source offset.
    passages = {item.start: item for item, _ in candidates}
    selected = list(passages.values())[:MAX_REVIEW_PASSAGES]
    scores = dict(zip((item.start for item in selected), model.scores([item.text for item in selected]), strict=True))
    return [
        make_concern(category, passage, review=True)
        for passage, category in candidates if scores.get(passage.start, 0) >= model.threshold
    ]
