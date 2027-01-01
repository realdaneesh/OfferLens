from app.services.analysis import analyse_text

DETAIL_LABELS = {"compensation": "compensation", "notice_period": "notice_period", "probation_period": "probation"}
CONCERN_LABELS = {
    "Upfront fee": "upfront_payment", "Security deposit": "upfront_payment",
    "Password or OTP request": "personal_information", "Urgent acceptance deadline": "acceptance_deadline",
    "Employment bond": "employment_bond", "Financial penalty": "financial_penalty",
    "Unclear compensation": "compensation",
}


def classify_rules(texts: list[str]) -> list[list[str]]:
    """Expose the legacy engine's existing findings as topic predictions."""
    predictions = []
    for text in texts:
        report = analyse_text(text)
        labels = {label for key, label in DETAIL_LABELS.items() if getattr(report.details, key) is not None}
        labels.update(
            CONCERN_LABELS[concern.category]
            for concern in report.concerns if concern.category in CONCERN_LABELS
        )
        predictions.append(sorted(labels))
    return predictions
