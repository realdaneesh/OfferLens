import unittest
from unittest.mock import patch

import httpx

from app.main import app
from app.models.analysis import PageSpan
from app.services.classifier import analyse_document
from app.services.financial_obligations import scan_offer_concerns


class FinancialObligationTests(unittest.TestCase):
    def test_structured_fields_are_exact_source_slices(self):
        clause = "If you resign within 14 months, you must repay\r\n₹42,000 in training costs."
        text = "🎓 Training terms\r\n" + clause
        report = analyse_document(text, [], None)
        obligation, = report.financial_obligations
        self.assertEqual(obligation.kind, "training_repayment")
        self.assertEqual(report.concerns[0].category, "Financial penalty")
        expected = {
            "evidence": clause,
            "condition": "If you resign within 14 months",
            "duration": "14 months",
            "amount": "₹42,000",
            "responsible_party": "you",
        }
        for field, value in expected.items():
            with self.subTest(field=field):
                span = getattr(obligation, field)
                self.assertEqual(span.text, value)
                self.assertEqual(text[span.start:span.end], value)
        self.assertGreater(obligation.responsible_party.start, obligation.condition.end)

    def test_amounts_do_not_leak_from_salary_or_notice(self):
        text = "Base salary: INR 9 LPA; if you leave early, the employee must repay training expenses."
        _, _, obligations = scan_offer_concerns(text)
        obligation, = obligations
        self.assertIsNone(obligation.amount)
        self.assertIsNone(obligation.duration)
        self.assertEqual(obligation.condition.text, "if you leave early")
        self.assertEqual(obligation.responsible_party.text, "the employee")

    def test_amount_formula_is_not_a_duration(self):
        text = "Early resignation triggers liquidated damages equal to two months’ basic salary."
        _, _, obligations = scan_offer_concerns(text)
        obligation, = obligations
        self.assertEqual(obligation.kind, "liquidated_damages")
        self.assertEqual(obligation.condition.text, "Early resignation")
        self.assertEqual(obligation.amount.text, "two months’ basic salary")
        self.assertIsNone(obligation.duration)
        self.assertIsNone(obligation.responsible_party)

    def test_commitment_and_clawback_are_both_preserved(self):
        text = "You must remain employed for three years or repay 75% of the tuition costs."
        findings, _, obligations = scan_offer_concerns(text)
        self.assertEqual({item.category for item in findings}, {"Employment bond", "Financial penalty"})
        minimum, repayment = obligations
        self.assertEqual(minimum.kind, "minimum_service")
        self.assertEqual(minimum.duration.text, "three years")
        self.assertIsNone(minimum.amount)
        self.assertEqual(repayment.kind, "training_repayment")
        self.assertEqual(repayment.amount.text, "75% of the tuition costs")

    def test_employee_and_employer_directions_are_separate(self):
        cases = {
            "The company must pay you liquidated damages if it cancels the offer.": (),
            "The employee is not required to repay training expenses.": (),
            "No training costs are deducted from wages.": (),
            "Your employer pays approved course fees after you submit receipts.": (),
            "The employer may not retain your final salary for missing a handover.": (),
            "Training costs are excluded from the permitted payroll deductions.": (),
            "Permitted payroll deductions are capped at fifty percent of your final pay.": (),
            "Preapproval for tuition reimbursement is required from the department director.": (),
            "You must pay a separate placement fee.": (),
            "A retirement contribution and provident fund are deducted from your monthly salary.": (),
            "The company may deduct the equipment repair cost from your monthly pay.": ("payroll_deduction",),
            "We reserve the right to deduct training costs from final settlement.": ("final_settlement_deduction",),
            "We will not charge for the course, but the worker will pay an early exit fee.": ("early_exit_charge",),
            "The company reimburses tuition, but the employee repays the cost upon early resignation.": ("repayment",),
            "The minimum service period is five years.": ("minimum_service",),
            "You must work the agreed notice period before your last day.": (),
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                _, _, obligations = scan_offer_concerns(text)
                self.assertEqual(tuple(item.kind for item in obligations), expected)

    def test_multiple_alternative_amounts_remain_unresolved(self):
        _, _, obligations = scan_offer_concerns(
            "The employee must pay liquidated damages of INR 20,000 or INR 40,000 if they resign."
        )
        self.assertIsNone(obligations[0].amount)

    def test_explicit_bond_amount_without_a_stated_exit_charge(self):
        text = "The employee must sign a service bond of INR 32,000 for one year."
        _, _, obligations = scan_offer_concerns(text)
        bond, = obligations
        self.assertEqual(bond.kind, "minimum_service")
        self.assertEqual(bond.amount.text, "INR 32,000")
        self.assertEqual(bond.duration.text, "one year")


class FinancialObligationApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_returns_exact_offsets_on_an_ocr_review_page_without_inference(self):
        first = "📄 Offer details."
        second = "The employer can withhold ₹5,000 from your final settlement."
        text = first + "\n\n" + second
        pages = [
            PageSpan(page_number=1, start=0, end=len(first)),
            PageSpan(page_number=2, start=len(first) + 2, end=len(text)),
        ]
        with patch.object(app.state, "clause_classifier", None, create=True):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as client:
                response = await client.post("/api/analyse-text", json={
                    "text": text, "page_spans": [page.model_dump() for page in pages],
                })
        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertIsNone(result["clause_classification"])
        obligation, = result["financial_obligations"]
        self.assertEqual(obligation["kind"], "final_settlement_deduction")
        self.assertEqual(obligation["evidence"]["text"], second)
        amount = obligation["amount"]
        self.assertEqual(text[amount["start"]:amount["end"]], "₹5,000")


if __name__ == "__main__":
    unittest.main()
