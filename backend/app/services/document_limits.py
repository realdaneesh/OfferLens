from time import monotonic

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_PDF_PAGES = 25
MAX_IMAGE_SIDE = 10_000
MAX_IMAGE_PIXELS = 24_000_000
DOCUMENT_TIMEOUT = 60.0
PAGE_OCR_TIMEOUT = 12.0


class DocumentError(Exception):
    def __init__(self, code: str, message: str, status: int = 422):
        super().__init__(message)
        self.code = code
        self.status = status


def ensure_upload_size(content: bytes) -> None:
    if len(content) > MAX_UPLOAD_BYTES:
        raise DocumentError("file_too_large", "Choose a file no larger than 5 MB.", 413)
    if not content:
        raise DocumentError("empty_file", "The uploaded file is empty.")


def time_remaining(deadline: float) -> float:
    remaining = deadline - monotonic()
    if remaining <= 0:
        raise DocumentError("ocr_timeout", "Document processing timed out. Try a shorter document or paste the text.", 504)
    return remaining
