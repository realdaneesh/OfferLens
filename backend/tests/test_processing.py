import asyncio
import unittest
from threading import Event
from unittest.mock import patch

import httpx
from fastapi import HTTPException

from app.api.processing import RequestBudget, WorkPool
from app.main import app
from app.services.classifier import analyse_document


class ProcessingTests(unittest.IsolatedAsyncioTestCase):
    async def test_queued_work_is_bounded_and_timeout_holds_running_slot(self):
        gate = Event()
        pool = WorkPool("test-processing", workers=1, waiting=0)
        self.assertTrue(pool.reserve())
        self.assertFalse(pool.reserve())
        with self.assertRaises(TimeoutError):
            await pool.run_reserved(lambda: gate.wait(1), timeout=0.01)
        self.assertFalse(pool.reserve())
        gate.set()
        for _ in range(100):
            if pool.reserve():
                pool.abandon()
                break
            await asyncio.sleep(0.01)
        else:
            self.fail("The completed worker did not release its slot")
        pool.executor.shutdown(wait=True)

    async def test_busy_analysis_rejects_before_reading_document(self):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as client:
            with patch("app.api.offers.ANALYSIS_POOL.reserve", return_value=False):
                response = await client.post("/api/analyse-text", json={"text": "Private offer text"})
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.headers["retry-after"], "2")
        self.assertEqual(response.json()["detail"]["code"], "service_busy")
        self.assertNotIn("Private offer text", response.text)

    def test_rate_budget_expires_and_separates_analysis_from_upload(self):
        now = [0.0]
        budget = RequestBudget(analysis_limit=2, upload_limit=1, global_limit=3, clock=lambda: now[0])
        budget.admit("analysis", "client-a")
        budget.admit("analysis", "client-a")
        with self.assertRaises(HTTPException) as limited:
            budget.admit("analysis", "client-a")
        self.assertEqual(limited.exception.status_code, 429)
        budget.admit("upload", "client-a")
        with self.assertRaises(HTTPException):
            budget.admit("upload", "client-b")
        now[0] = 61
        budget.admit("upload", "client-b")

    def test_duplicate_clause_is_scored_once_per_request(self):
        class RecordingClassifier:
            name = "tfidf"
            def __init__(self):
                self.seen = []
            def classify(self, texts):
                self.seen = texts
                return [["notice_period"] for _ in texts]

        model = RecordingClassifier()
        text = "Either party may terminate employment with 30 days notice.\n\nEither party may terminate employment with 30 days notice."
        result = analyse_document(text, [], model)
        self.assertEqual(result.classification_status, "model")
        self.assertEqual(len(model.seen), 1)
        self.assertEqual(len(result.clause_classification.clauses), 2)
        self.assertIsNotNone(result.model_inference_ms)

    def test_model_contention_keeps_rules_and_reports_fallback(self):
        class BusySlot:
            def acquire(self, **_):
                return False

        with patch("app.services.classifier.CLASSIFICATION_SLOTS", BusySlot()):
            result = analyse_document("A registration fee is required before joining.", [], object())
        self.assertEqual(result.fallback_reason, "model_busy")
        self.assertEqual(result.classification_status, "rules_only")
        self.assertTrue(result.concerns)
