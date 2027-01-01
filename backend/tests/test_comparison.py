import unittest
from unittest.mock import patch

import httpx

from app.main import app
from app.services.classifier import analyse_document


class ComparisonTermsTests(unittest.TestCase):
    def parse(self, text):
        report = analyse_document(text, [], None)
        for items in report.comparison_terms.values():
            for term in items:
                self.assertEqual(text[term.evidence.start:term.evidence.end], term.evidence.text)
        return report

    def test_monthly_annual_and_distinct_pay_bases(self):
        records = self.parse(
            "📄 Compensation\nMonthly gross salary: USD 8,000.\n"
            "Net salary: USD 6,500 per month\n"
            "Annual CTC: INR 12 LPA\n"
            "Base salary: INR 72,000 per month, plus an annual bonus of INR 90,000.\n"
            "Fixed stipend: INR 28,000 per month"
        ).comparison_terms
        self.assertEqual(
            [(item.pay.basis, item.pay.currency, item.pay.annual_equivalent) for item in records["compensation"]],
            [("Gross salary", "USD", "96000"), ("Net salary", "USD", "78000"), ("CTC", "INR", "1200000")],
        )
        self.assertEqual(
            [(item.pay.basis, item.pay.annual_equivalent) for item in records["guaranteed_pay"]],
            [("Base / fixed pay", "864000"), ("Fixed stipend", "336000")],
        )
        self.assertEqual(len(records["variable_pay"]), 1)
        self.assertIsNone(records["variable_pay"][0].pay.annual_equivalent)
        self.assertIn("annual bonus", records["variable_pay"][0].evidence.text)

    def test_rates_abstain_for_unspecified_units_ranges_and_conditional_pay(self):
        for source in (
            "Salary: EUR 4,800", "Salary: $4,800 per month",
            "Salary: GBP 24 per hour", "Salary: INR 14,000 per week",
            "Stipend: INR 20,000 per month subject to completion",
            "Salary: EUR 2,000 to 3,000 per month",
            "Salary: INR 20,000 monthly during probation",
            "Annual salary: INR 50,000 per month",
            "Salary: INR 28,000 per month for the first six months",
            "CTC: 8 LPA",
        ):
            with self.subTest(source=source):
                item, = self.parse(source).comparison_terms["compensation"]
                self.assertIsNone(item.pay.annual_equivalent)
        salary, = self.parse("Salary: EUR 2,700 per calendar month").comparison_terms["compensation"]
        self.assertEqual(salary.pay.annual_equivalent, "32400")
        salary, = self.parse("Salary: INR 1,20,000 per month").comparison_terms["compensation"]
        self.assertEqual(salary.pay.annual_equivalent, "1440000")

    def test_distinguishes_missing_explicit_absence_and_other_terms(self):
        result = self.parse(
            "Probation: None\nNotice period: TBD\nNo employment bond is required.\n"
            "No variable pay is included.\nBenefits: Health insurance and paid leave\n"
            "Work mode: Hybrid\nLocation: Pune\nDuration: 6 months"
        ).comparison_terms
        self.assertNotIn("company_name", result)
        self.assertEqual(result["probation_period"][0].state, "absent")
        self.assertEqual(result["notice_period"][0].state, "unknown")
        self.assertEqual(result["employment_bond"][0].state, "absent")
        self.assertEqual(result["variable_pay"][0].state, "absent")
        self.assertEqual(result["work_location"][0].value, "Pune")
        self.assertEqual(result["work_mode"][0].value, "Hybrid")
        self.assertEqual(result["duration"][0].value, "6 months")
        self.assertIn("paid leave", result["benefits"][0].value)
        self.assertNotIn("work_location", self.parse("Work mode: Remote").comparison_terms)
        explicit = self.parse("Notice period: 0 days\nNo financial obligations apply.").comparison_terms
        self.assertEqual(explicit["notice_period"][0].state, "absent")
        self.assertEqual(explicit["financial_obligations"][0].state, "absent")

    def test_preserves_conflicts_and_financial_obligations(self):
        result = self.parse(
            "Salary: USD 80,000 per year\nSalary: USD 85,000 per year\n"
            "Notice period: 15 calendar days\nNotice period: 30 calendar days\n"
            "If the trainee leaves before two years, they must repay INR 42,000 in training costs."
        )
        self.assertEqual(len(result.comparison_terms["compensation"]), 2)
        self.assertEqual(len(result.comparison_terms["notice_period"]), 2)
        conflicts = [item for item in result.concerns if item.category == "Conflicting employment terms"]
        self.assertEqual(len(conflicts), 2)
        for conflict in conflicts:
            self.assertIsNotNone(conflict.related_evidence)
        obligation, = result.financial_obligations
        self.assertEqual(obligation.amount.text, "INR 42,000")
        self.assertEqual(obligation.kind, "training_repayment")


class ComparisonApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_returns_exact_reviewed_pdf_offsets_even_when_ml_is_unavailable(self):
        front = "📄 Reviewed terms"
        second = "Stipend: INR 25,000 monthly"
        text = f"{front}\n\n{second}"
        pages = [{"page_number": 1, "start": 0, "end": len(front)},
                 {"page_number": 2, "start": len(front) + 2, "end": len(text)}]
        with patch.object(app.state, "clause_classifier", None, create=True):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as client:
                response = await client.post("/api/analyse-text", json={"text": text, "page_spans": pages})
        self.assertEqual(response.status_code, 200)
        comparison, = response.json()["comparison_terms"]["compensation"]
        evidence = comparison["evidence"]
        self.assertEqual(text[evidence["start"]:evidence["end"]], second)
        self.assertEqual(evidence["start"], pages[1]["start"])
        self.assertEqual(comparison["pay"]["annual_equivalent"], "300000")


if __name__ == "__main__":
    unittest.main()
