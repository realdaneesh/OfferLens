import unittest
from unittest.mock import Mock, patch

from app.services.classifier import analyse_document
from app.services.concerns import scan_concerns


class ContextualConcernsTests(unittest.TestCase):
    def test_obligations_are_distinct_from_benign_mentions(self):
        cases = {
            "An application charge of INR 900 becomes payable when you register.": {"Upfront fee"},
            "Purchase the approved laptop from our vendor before starting.": {"Upfront fee"},
            "We pay for the required training before you join.": set(),
            "Ordinary tax deductions apply to payroll.": set(),
            "The employee can recover a tuition overpayment through the bursar.": set(),
            "Stipend is payable only upon approval of the final project.": {"Unclear compensation"},
            "Approved timesheets determine the hours for which wages are paid.": set(),
            "The stipend is INR 8,000 per month, plus a discretionary bonus.": set(),
            "The employment bond requires you to serve for two years.": {"Employment bond"},
            "The software support service agreement governs response times.": set(),
            "The employee must repay training costs if they leave early.": {"Financial penalty"},
            "Failure to finish your notice may result in wages being withheld.": {"Financial penalty"},
            "Provide the bank verification code to the recruiter.": {"Password or OTP request"},
            "Submit the verification code in the official employee portal.": set(),
            "Type your UPI PIN into the chat.": {"Password or OTP request"},
            "Reply to accept within 20 minutes.": {"Urgent acceptance deadline"},
            "Confirm acceptance within 72 hours.": set(),
            "Please do not accept this offer immediately.": set(),
            "No registration fee is required and you must send your OTP to the recruiter.": {"Password or OTP request"},
            "An application fee is waived, but a training charge is payable.": {"Upfront fee"},
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                findings, _ = scan_concerns(text)
                self.assertEqual({finding.category for finding in findings}, expected)

    def test_contradiction_requires_comparable_terms_and_preserves_both_spans(self):
        text = "📄 Terms\nSalary: INR 10 LPA\nSalary: INR 1,200,000 per year"
        findings, _ = scan_concerns(text)
        self.assertEqual(len(findings), 1)
        finding = findings[0]
        self.assertEqual(finding.category, "Conflicting employment terms")
        self.assertTrue(finding.requires_review)
        for passage in (finding.evidence, finding.related_evidence):
            self.assertEqual(text[passage.start:passage.end], passage.text)
        for equivalent in ("Salary: INR 1,000,000 per year", "Salary: INR 80,000 per month",
                           "Salary: INR 1,200,000 per year after probation", "Base pay: INR 1,200,000 per year"):
            with self.subTest(equivalent=equivalent):
                self.assertFalse(scan_concerns("Salary: INR 10 LPA\n" + equivalent)[0])

    def test_semantic_review_uses_a_context_gate_and_may_abstain(self):
        text = (
            "Thanks for applying.\nThe recruiter asks applicants to purchase their laptop from its supplier.\n"
            "A registration fee is payable."
        )
        model = Mock(threshold=0.55)
        model.scores.return_value = [0.6]
        report = analyse_document(text, [], None, model)
        self.assertEqual([(item.category, item.requires_review) for item in report.concerns],
                         [("Upfront fee", True), ("Upfront fee", False)])
        model.scores.assert_called_once_with(["The recruiter asks applicants to purchase their laptop from its supplier."])
        model.scores.return_value = [0.4]
        self.assertEqual(len(analyse_document(text, [], None, model).concerns), 1)
        with patch.object(model, "scores", side_effect=ValueError("sensitive text")):
            with self.assertLogs("app.services.classifier", level="WARNING") as logs:
                self.assertEqual(len(analyse_document(text, [], None, model).concerns), 1)
            self.assertNotIn("sensitive text", " ".join(logs.output))

    def test_wrapped_currency_retains_unicode_and_newline(self):
        text = "📨 Offer\r\nTo start, you must pay\r\nINR 900 in application charges."
        findings, _ = scan_concerns(text)
        self.assertEqual(len(findings), 1)
        evidence = findings[0].evidence
        self.assertEqual(evidence.text, "To start, you must pay\r\nINR 900 in application charges.")
        self.assertEqual(text[evidence.start:evidence.end], evidence.text)


if __name__ == "__main__":
    unittest.main()
