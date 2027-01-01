import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx
import numpy as np

from app.main import app
from app.models.analysis import PageSpan
from app.services.analysis import analyse_text
from app.services.classifier import accepted_labels, analyse_document, load_classifier
from app.services.clauses import MAX_CLASSIFIED_CLAUSES, segment_clauses


class StubClassifier:
    name = "tfidf"

    def __init__(self, labels: list[str]):
        self.labels = labels

    def classify(self, texts: list[str]) -> list[list[str]]:
        return [self.labels for _ in texts]


class ClauseTests(unittest.TestCase):
    def test_clause_abstention_gates_otherwise_eligible_labels(self):
        scores = np.array([[0.49, 0.46, 0.12], [0.61, 0.45, 0.2], [0.59, 0.44, 0.1]])
        self.assertEqual(accepted_labels(scores, 0.45, 0.59).tolist(), [
            [False, False, False], [True, True, False], [True, False, False],
        ])

    def test_exact_unicode_evidence_and_original_page_numbers(self):
        first = "✉️ Terms\nPay: ₹50,000 per month; medical cover is available."
        second = "🔎 Either party may end the role with 30 days’ written notice."
        text = first + "\n\n" + second
        pages = [
            PageSpan(page_number=1, start=0, end=len(first)),
            PageSpan(page_number=3, start=len(first) + 2, end=len(text)),
        ]
        clauses = list(segment_clauses(text, pages))
        self.assertEqual([item.page_number for item in clauses], [1, 1, 1, 3])
        for item in clauses:
            self.assertEqual(text[item.start:item.end], item.text)
        self.assertEqual(clauses[-1].text, second)

    def test_abstention_and_bounded_inference(self):
        text = "\n".join(f"General term {index}" for index in range(MAX_CLASSIFIED_CLAUSES + 3))
        result = analyse_document(text, [], StubClassifier([]))
        classification = result.clause_classification
        self.assertIsNotNone(classification)
        self.assertEqual(classification.total_clauses, MAX_CLASSIFIED_CLAUSES + 3)
        self.assertEqual(len(classification.clauses), MAX_CLASSIFIED_CLAUSES)
        self.assertTrue(all(not clause.labels for clause in classification.clauses))

    def test_topics_are_not_risk_and_explicit_requirements_still_flag(self):
        classifier = StubClassifier(["upfront_payment", "fee_exemption"])
        for text in (
            "No registration fee is required.",
            "An onboarding fee is optional.",
            "The registration fee schedule is attached for reference.",
        ):
            with self.subTest(text=text):
                result = analyse_document(text, [], classifier)
                self.assertEqual(result.concerns, [])
                self.assertEqual(result.clause_classification.clauses[0].labels, classifier.labels)

        text = "No registration fee is required, but the onboarding fee of INR 950 must be paid."
        result = analyse_document(text, [], classifier)
        self.assertEqual([finding.category for finding in result.concerns], ["Upfront fee"])
        self.assertEqual(result.concerns[0].evidence.text, text)

    def test_hybrid_new_candidate_requires_explicit_pay_to_join_wording(self):
        classifier = StubClassifier(["upfront_payment"])
        text = "You must pay for training before you can get the job."
        legacy = analyse_text(text)
        self.assertEqual(legacy.concerns, [])
        enhanced = analyse_document(text, [], classifier)
        self.assertEqual(enhanced.concerns[0].evidence.text, text)
        self.assertEqual(analyse_document(
            "You do not need to pay for training before you can get the job.", [], classifier
        ).concerns, [])
        self.assertEqual(enhanced.details, legacy.details)

    def test_unavailable_and_failed_models_return_rules_only(self):
        with TemporaryDirectory() as directory:
            path = Path(directory)
            with self.assertLogs("app.services.classifier", level="WARNING"):
                self.assertIsNone(load_classifier(path / "missing.joblib", path))
        text = "A registration fee is required."
        expected = analyse_text(text)
        unavailable = analyse_document(text, [], None)
        self.assertEqual(unavailable.model_copy(update={"fallback_reason": None}), expected)
        self.assertEqual(unavailable.fallback_reason, "model_unavailable")
        with patch.object(StubClassifier, "classify", side_effect=ValueError("PRIVATE OFFER WORDS")):
            with self.assertLogs("app.services.classifier", level="WARNING") as messages:
                failed = analyse_document(text, [], StubClassifier([]))
                self.assertEqual(failed.model_copy(update={"fallback_reason": None}), expected)
                self.assertEqual(failed.fallback_reason, "model_error")
        self.assertNotIn("PRIVATE OFFER WORDS", " ".join(messages.output))


class ClauseApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_api_validates_spans_and_returns_page_evidence(self):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as client:
            text = "🔎 Stipend: INR 24,000."
            with patch.object(app.state, "clause_classifier", StubClassifier(["compensation"]), create=True):
                response = await client.post("/api/analyse-text", json={
                    "text": text, "page_spans": [{"page_number": 2, "start": 0, "end": len(text)}],
                })
            invalid = await client.post("/api/analyse-text", json={
                "text": text, "page_spans": [{"page_number": 2, "start": 1, "end": len(text)}],
            })
        self.assertEqual(response.status_code, 200)
        evidence = response.json()["clause_classification"]["clauses"][0]["evidence"]
        self.assertEqual(evidence["page_number"], 2)
        self.assertEqual(text[evidence["start"]:evidence["end"]], evidence["text"])
        self.assertEqual(invalid.status_code, 422)
        self.assertNotIn(text, invalid.text)


if __name__ == "__main__":
    unittest.main()
