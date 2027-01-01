import unittest
from unittest.mock import patch

import httpx
from pydantic import ValidationError

from app.config import Settings
from app.main import app


class SecurityTests(unittest.IsolatedAsyncioTestCase):
    def test_cors_requires_exact_origins(self):
        for invalid in ("*", "https://*.example.com", "https://example.com/path", "https://user@example.com"):
            with self.subTest(invalid=invalid), self.assertRaises(ValidationError):
                Settings(cors_origins=[invalid])

    def test_production_requires_https_cors(self):
        with self.assertRaises(ValidationError):
            Settings(app_env="production", cors_origins=["http://example.com"])
        configured = Settings(app_env="production", cors_origins=["https://example.com"])
        self.assertEqual(configured.cors_origins, ["https://example.com"])

    async def test_cors_rejects_unlisted_browser_origin(self):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as client:
            allowed = await client.get("/health", headers={"Origin": "http://127.0.0.1:5173"})
            denied = await client.get("/health", headers={"Origin": "https://unlisted.example"})
        self.assertEqual(allowed.headers.get("access-control-allow-origin"), "http://127.0.0.1:5173")
        self.assertNotIn("access-control-allow-origin", denied.headers)

    async def test_processing_exception_does_not_echo_sensitive_input(self):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as client:
            with patch("app.api.offers.extract_image", side_effect=RuntimeError("PRIVATE OFFER WORDS")):
                response = await client.post("/api/extract-image", files={
                    "file": ("private.png", b"PRIVATE OFFER WORDS", "image/png"),
                })
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json()["detail"]["code"], "processing_failed")
        self.assertNotIn("PRIVATE OFFER WORDS", response.text)

    async def test_processing_timeouts_return_sanitized_errors(self):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as client:
            with patch("app.api.offers.ANALYSIS_POOL.reserve", return_value=True), patch(
                "app.api.offers.ANALYSIS_POOL.run_reserved", side_effect=TimeoutError
            ):
                analysis = await client.post("/api/analyse-text", json={"text": "PRIVATE OFFER WORDS"})
            with patch("app.api.offers.EXTRACTION_POOL.reserve", return_value=True), patch(
                "app.api.offers.EXTRACTION_POOL.run_reserved", side_effect=TimeoutError
            ):
                extraction = await client.post("/api/extract-image", files={
                    "file": ("private.png", b"PRIVATE OFFER WORDS", "image/png"),
                })
        self.assertEqual(analysis.status_code, 504)
        self.assertEqual(analysis.json()["detail"]["code"], "analysis_timeout")
        self.assertEqual(extraction.status_code, 504)
        self.assertEqual(extraction.json()["detail"]["code"], "processing_timeout")
        self.assertNotIn("PRIVATE OFFER WORDS", analysis.text + extraction.text)
