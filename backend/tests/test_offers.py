import unittest
from io import BytesIO
from unittest.mock import patch

import httpx
from pypdf import PdfReader, PdfWriter

from app.main import app
from app.services.pdf import MAX_PDF_BYTES
from tests.pdf_fixtures import sample_pdf


class OffersTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.client = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://testserver"
        ))

    async def analyse(self, text: str) -> dict:
        response = await self.client.post("/api/analyse-text", json={"text": text})
        self.assertEqual(response.status_code, 200, response.json())
        return response.json()

    async def upload(self, payload: bytes):
        return await self.client.post("/api/extract-pdf", files={"file": ("offer.pdf", payload, "application/pdf")})

    def missing_code(self, response, status: int, code: str) -> None:
        self.assertEqual(response.status_code, status, response.text)
        self.assertEqual(response.json()["detail"]["code"], code)

    async def test_standard_internship_pdf_to_report(self) -> None:
        text = "\n".join((
            "Company: Aperture Studio",
            "Job Title: Product Design Intern",
            "Employment Type: Internship",
            "Monthly stipend: INR 28,000 per month",
            "Duration: 6 months",
            "Joining Date: 2 February 2027",
            "Work Location: Bengaluru",
            "Notice Period: 30 calendar days",
            "Probation Period: 1 month",
            "Employment conditions: This offer is subject to a background check.",
        ))
        extracted = await self.upload(sample_pdf(text))
        self.assertEqual(extracted.status_code, 200, extracted.text)
        document = extracted.json()
        self.assertEqual(document["page_count"], 1)
        self.assertEqual(document["image_only_pages"], [])
        details = (await self.analyse(document["text"]))["details"]
        for field, value in {
            "company_name": "Aperture Studio",
            "job_title": "Product Design Intern",
            "employment_type": "Internship",
            "compensation": "INR 28,000 per month",
            "duration": "6 months",
            "joining_date": "2 February 2027",
            "work_location": "Bengaluru",
            "notice_period": "30 calendar days",
            "probation_period": "1 month",
        }.items():
            with self.subTest(field=field):
                self.assertEqual(details[field]["value"], value)
                passage = details[field]["evidence"]
                self.assertEqual(document["text"][passage["start"]:passage["end"]], passage["text"])
        self.assertIn("background check", details["employment_conditions"][0]["text"])

    async def test_full_time_offer_in_prose(self) -> None:
        text = (
            "We are pleased to offer you the position of Software Engineer at Northwind Labs.\n"
            "This is a full-time position. Your annual salary will be USD 85,000 per year.\n"
            "You will start on March 5, 2027. You will be based in Toronto.\n"
            "You are required to give 30 days’ written notice."
        )
        details = (await self.analyse(text))["details"]
        self.assertEqual(details["company_name"]["value"], "Northwind Labs")
        self.assertEqual(details["job_title"]["value"], "Software Engineer")
        self.assertEqual(details["employment_type"]["value"], "full-time")
        self.assertEqual(details["compensation"]["value"], "USD 85,000 per year")
        self.assertEqual(details["joining_date"]["value"], "March 5, 2027")
        self.assertEqual(details["work_location"]["value"], "Toronto")
        self.assertEqual(details["notice_period"]["value"], "30 days")

    async def test_payment_evidence_uses_the_exact_occurrence(self) -> None:
        sentence = "Pay an onboarding fee of ₹2,500 before your start date."
        text = f"📨 Offer notice\n{sentence}\n\n{sentence}"
        result = await self.analyse(text)
        self.assertIsNone(result["details"]["compensation"])
        matches = [item for item in result["concerns"] if item["category"] == "Upfront fee"]
        self.assertEqual(len(matches), 2)
        for finding, start in zip(matches, (text.index(sentence), text.rindex(sentence)), strict=True):
            self.assertEqual(finding["evidence"], {"text": sentence, "start": start, "end": start + len(sentence)})
            self.assertTrue(finding["explanation"])
            self.assertTrue(finding["question"].endswith("?"))

    async def test_negation_and_later_affirmative_request(self) -> None:
        text = (
            "No registration fee is required. Security deposits are not required.\n"
            "Never share your OTP. The onboarding fee is waived. We do not guarantee placement."
        )
        self.assertEqual((await self.analyse(text))["concerns"], [])
        sentence = "No registration fee is required, but an onboarding fee of INR 2,500 is mandatory."
        flagged = (await self.analyse(sentence))["concerns"]
        self.assertEqual([item["category"] for item in flagged], ["Upfront fee"])
        self.assertEqual(flagged[0]["evidence"]["text"], sentence)

    async def test_all_remaining_categories(self) -> None:
        text = (
            "A refundable security deposit is required.\n"
            "Send your OTP to the recruiter.\n"
            "You are promised guaranteed job placement.\n"
            "Accept this offer within 24 hours.\n"
            "You must sign an employment bond.\n"
            "A financial penalty applies if you leave early.\n"
            "Compensation will be discussed later."
        )
        result = await self.analyse(text)
        self.assertEqual({item["category"] for item in result["concerns"]}, {
            "Security deposit", "Password or OTP request", "Guaranteed placement",
            "Urgent acceptance deadline", "Employment bond", "Financial penalty", "Unclear compensation",
        })
        self.assertIsNone(result["details"]["compensation"])

    async def test_explicit_terms_and_unconfirmed_salary(self) -> None:
        result = await self.analyse(
            "This is a six-month internship. The role is remote.\n"
            "Salary: To be confirmed on 5 March.\n"
            "Employment conditions:\nYou must hold a valid work permit.\n"
            "\nBest regards,\nArbor Research"
        )
        details = result["details"]
        self.assertEqual(details["duration"]["value"], "six-month")
        self.assertEqual(details["work_location"]["value"], "remote")
        self.assertIsNone(details["compensation"])
        self.assertIn("work permit", details["employment_conditions"][0]["text"])
        self.assertEqual(len(details["employment_conditions"]), 1)
        self.assertEqual(result["concerns"][0]["category"], "Unclear compensation")

    async def test_missing_information_is_null(self) -> None:
        result = await self.analyse("Thank you for taking the time to speak with us.")
        self.assertTrue(all(value is None for value in result["details"].values()))
        self.assertEqual(result["concerns"], [])

    async def test_invalid_and_corrupted_pdf(self) -> None:
        for payload in (b"not a pdf", b"%PDF-1.7\ncorrupted"):
            with self.subTest(payload=payload):
                self.missing_code(await self.upload(payload), 422, "invalid_pdf")

    async def test_scanned_pdf_returns_ocr_text(self) -> None:
        with patch("app.services.pdf.recognize", return_value="Company: Cedar Research"):
            response = await self.upload(sample_pdf(scanned=True))
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["pages"][0]["method"], "ocr")
        self.assertEqual(response.json()["text"], "Company: Cedar Research")

    async def test_mixed_pdf_reports_scan_only_pages(self) -> None:
        writer = PdfWriter()
        readable = PdfReader(BytesIO(sample_pdf("Company: Arbor Research")))
        scanned = PdfReader(BytesIO(sample_pdf(scanned=True)))
        writer.add_page(readable.pages[0])
        writer.add_page(scanned.pages[0])
        with BytesIO() as output:
            writer.write(output)
            with patch("app.services.pdf.recognize", return_value=""):
                response = await self.upload(output.getvalue())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertEqual(response.json()["image_only_pages"], [2])
        self.assertEqual(response.json()["text"], "Company: Arbor Research")

    async def test_empty_encrypted_and_oversized_pdfs(self) -> None:
        self.missing_code(await self.upload(b""), 422, "empty_pdf")
        self.missing_code(await self.upload(sample_pdf()), 422, "empty_pdf")
        self.missing_code(await self.upload(sample_pdf("Confidential offer", encrypted=True)), 422, "encrypted_pdf")
        self.missing_code(await self.upload(sample_pdf("Offer", pages=26)), 413, "too_many_pages")
        self.missing_code(await self.upload(b"x" * (MAX_PDF_BYTES + 1)), 413, "pdf_too_large")

    async def test_empty_invalid_and_long_text_errors_are_sanitized(self) -> None:
        response = await self.client.post("/api/analyse-text", json={"text": " \n  "})
        self.missing_code(response, 422, "empty_text")
        response = await self.client.post("/api/analyse-text", json={"text": {"private": "Do not echo me"}})
        self.missing_code(response, 422, "invalid_text")
        self.assertNotIn("Do not echo me", response.text)
        response = await self.client.post("/api/analyse-text", json={"text": "x" * 100_001})
        self.missing_code(response, 413, "text_too_long")

    async def test_local_frontend_can_post(self) -> None:
        response = await self.client.options("/api/analyse-text", headers={
            "Origin": "http://127.0.0.1:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Access-Control-Allow-Origin"], "http://127.0.0.1:5173")


if __name__ == "__main__":
    unittest.main()
