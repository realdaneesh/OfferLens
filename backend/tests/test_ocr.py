import unittest
from io import BytesIO
from unittest.mock import patch

import httpx
from PIL import Image
from pypdf import PdfReader, PdfWriter

from app.main import app
from app.services.document_limits import DocumentError
from app.services.ocr import find_tesseract, preprocess
from tests.ocr_fixtures import encode_image, offer_image, scan_pdf
from tests.pdf_fixtures import sample_pdf


class OCRTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.client = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://testserver"
        ))

    async def upload(self, kind: str, name: str, data: bytes) -> httpx.Response:
        return await self.client.post(f"/api/extract-{kind}", files={"file": (name, data)})

    async def test_text_pdf_never_calls_ocr(self) -> None:
        with patch("app.services.pdf.recognize") as recognize:
            response = await self.upload("pdf", "text.pdf", sample_pdf("Company: Cedar Research"))
        recognize.assert_not_called()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["pages"], [
            {"page_number": 1, "method": "text", "text": "Company: Cedar Research", "issue": None},
        ])

    async def test_ocr_runs_once_on_mixed_pdf_and_native_text_is_preserved(self) -> None:
        with patch("app.services.pdf.recognize", return_value="Stipend: INR 24,000 per month") as recognize:
            response = await self.upload("pdf", "mixed.pdf", scan_pdf(mixed=True))
        recognize.assert_called_once()
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.headers["cache-control"], "no-store")
        data = response.json()
        self.assertEqual([(page["page_number"], page["method"]) for page in data["pages"]], [(1, "text"), (2, "ocr")])
        self.assertIn("Company: Cedar Research", data["pages"][0]["text"])
        self.assertEqual(data["pages"][1]["text"], "Stipend: INR 24,000 per month")

    async def test_native_page_number_over_scan_does_not_hide_ocr(self) -> None:
        writer = PdfWriter()
        writer.append(PdfReader(BytesIO(scan_pdf())))
        folio = PdfReader(BytesIO(sample_pdf("Page 1 of 1")))
        writer.pages[0].merge_page(folio.pages[0])
        with BytesIO() as output:
            writer.write(output)
            with patch("app.services.pdf.recognize", return_value="Company: Cedar Research") as recognize:
                response = await self.upload("pdf", "numbered-scan.pdf", output.getvalue())
        recognize.assert_called_once()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["pages"][0]["method"], "ocr")

    async def test_image_uploads_accept_only_supported_still_formats(self) -> None:
        with offer_image() as image:
            for kind, ext in [("PNG", "png"), ("JPEG", "jpg"), ("WEBP", "webp")]:
                with self.subTest(kind=kind):
                    with patch("app.services.images.recognize", return_value="Job Title: Research Intern"):
                        response = await self.upload("image", f"offer.{ext}", encode_image(image, kind))
                    self.assertEqual(response.status_code, 200, response.text)
                    self.assertEqual(response.json()["pages"][0]["method"], "ocr")
            unsupported = await self.upload("image", "unsupported.png", encode_image(image, "GIF"))
        self.assertEqual(unsupported.json()["detail"]["code"], "invalid_image")

    async def test_tiff_disguised_as_png_is_rejected_before_ocr(self) -> None:
        # Only the permitted decoders may open an untrusted upload, regardless
        # of its extension or claimed MIME type (Pillow CVE-2026-137940).
        with Image.new("I", (32, 32), 1000) as image:
            payload = encode_image(image, "TIFF")
        with patch("app.services.images.recognize") as recognize:
            response = await self.client.post("/api/extract-image", files={
                "file": ("disguised.png", payload, "image/png"),
            })
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["detail"]["code"], "invalid_image")
        recognize.assert_not_called()

    async def test_16bit_png_is_normalized_to_grayscale_for_ocr(self) -> None:
        with Image.new("I;16", (32, 32), 1000) as image:
            payload = encode_image(image)

        def check_preprocessing(image, deadline):
            with preprocess(image) as prepared:
                self.assertEqual(prepared.mode, "L")
            return "Company: Cedar Research"

        with patch("app.services.images.recognize", side_effect=check_preprocessing):
            response = await self.upload("image", "16-bit.png", payload)
        self.assertEqual(response.status_code, 200, response.text)

    async def test_corruption_and_resolution_limit(self) -> None:
        corrupt = await self.upload("image", "broken.png", b"not an image")
        self.assertEqual(corrupt.json()["detail"]["code"], "invalid_image")
        with Image.new("L", (10_001, 1)) as image:
            too_large = await self.upload("image", "huge.png", encode_image(image))
        self.assertEqual(too_large.status_code, 413)
        self.assertEqual(too_large.json()["detail"]["code"], "image_too_large")

    async def test_unavailable_engine_preserves_other_pages(self) -> None:
        with patch("app.services.ocr.shutil.which", return_value=None), patch(
            "app.services.ocr.settings.tesseract_cmd", "not-an-installed-tesseract"
        ):
            missing = await self.upload("pdf", "scanned.pdf", scan_pdf())
            mixed = await self.upload("pdf", "mixed.pdf", scan_pdf(mixed=True))
        self.assertEqual(missing.status_code, 503)
        self.assertEqual(missing.json()["detail"]["code"], "ocr_unavailable")
        self.assertEqual(mixed.status_code, 200)
        self.assertEqual(mixed.json()["pages"][0]["method"], "text")
        self.assertIn("unavailable", mixed.json()["pages"][1]["issue"])

    async def test_ocr_timeout_returns_safe_error(self) -> None:
        with offer_image() as image:
            payload = encode_image(image)
        with (
            patch("app.services.ocr.find_tesseract", return_value="tesseract"),
            patch("app.services.ocr.pytesseract.image_to_osd", return_value={}),
            patch("app.services.ocr.pytesseract.image_to_string", side_effect=RuntimeError("private subprocess data")),
        ):
            response = await self.upload("image", "offer.png", payload)
        self.assertEqual(response.status_code, 504)
        self.assertEqual(response.json()["detail"]["code"], "ocr_timeout")
        self.assertNotIn("private subprocess data", response.text)

    async def test_blank_image_and_poor_quality_image(self) -> None:
        with Image.new("RGB", (350, 300), "gray") as image:
            blank = await self.upload("image", "blank.png", encode_image(image))
        self.assertEqual(blank.json()["detail"]["code"], "unreadable_image")
        with offer_image(poor=True) as image:
            prepared = preprocess(image)
            self.assertEqual(prepared.mode, "L")
            self.assertGreater(prepared.width, image.width)
            with patch("app.services.images.recognize", return_value=""):
                poor = await self.upload("image", "poor.png", encode_image(image))
        self.assertEqual(poor.json()["detail"]["code"], "unreadable_image")

    async def test_exif_rotation_before_ocr(self) -> None:
        with Image.new("RGB", (360, 220), "white") as image:
            image.getexif()[274] = 6
            prepared = preprocess(image)
        self.assertGreater(prepared.height, prepared.width)

    async def test_real_tesseract_scan_and_corrected_image_analysis(self) -> None:
        try:
            find_tesseract()
        except DocumentError:
            self.skipTest("Tesseract executable is not installed or configured.")

        with offer_image() as image:
            uploaded = await self.upload("image", "internship.png", encode_image(image))
        scanned = await self.upload("pdf", "document.pdf", scan_pdf())
        mixed = await self.upload("pdf", "mixed.pdf", scan_pdf(mixed=True))
        for response in (uploaded, scanned, mixed):
            self.assertEqual(response.status_code, 200, response.text)
            self.assertIn("Cedar Research", response.json()["text"])
            self.assertEqual(response.json()["pages"][-1]["method"], "ocr")
        corrected = uploaded.json()["text"].replace("Cedar Research", "Cedar Research Lab")
        report = await self.client.post("/api/analyse-text", json={"text": corrected})
        self.assertEqual(report.status_code, 200)
        self.assertEqual(report.json()["details"]["company_name"]["value"], "Cedar Research Lab")


if __name__ == "__main__":
    unittest.main()
