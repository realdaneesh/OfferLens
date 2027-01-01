import logging
import math
import re
from io import BytesIO
from threading import Lock
from time import monotonic

import pypdfium2 as pdfium
from PIL import Image
from pypdf import PdfReader

from ..models.analysis import MAX_TEXT_CHARACTERS, ExtractedDocument, ExtractedPage
from .document_limits import (
    DOCUMENT_TIMEOUT,
    MAX_PDF_PAGES,
    MAX_UPLOAD_BYTES,
    DocumentError,
    ensure_upload_size,
    time_remaining,
)
from .ocr import recognize

MAX_PDF_BYTES = MAX_UPLOAD_BYTES
RENDER_PIXELS = 12_000_000
RENDER_SIDE = 4200
PDFIUM_LOCK = Lock()
PAGE_LABEL = re.compile(r"^\s*(?:page\s*)?\d+(?:\s*(?:of|/)\s*\d+)?\s*$", re.I)

# PDF parser diagnostics can include excerpts of malformed documents.
logging.getLogger("pypdf").setLevel(logging.CRITICAL + 1)
logging.getLogger("pypdfium2").setLevel(logging.CRITICAL + 1)


def native_pages(content: bytes, deadline: float) -> tuple[list[ExtractedPage], list[int]]:
    results = []
    candidates = []
    native_length = 0
    with BytesIO(content) as stream:
        reader = PdfReader(stream)
        if reader.is_encrypted:
            raise DocumentError("encrypted_pdf", "This PDF is encrypted. Upload an unlocked copy or paste its text.")
        if len(reader.pages) > MAX_PDF_PAGES:
            raise DocumentError("too_many_pages", "Choose a PDF with 25 pages or fewer.", 413)

        for number, page in enumerate(reader.pages, start=1):
            time_remaining(deadline)
            text = (page.extract_text() or "").strip()
            # Native text stays authoritative. A page-number overlay on a
            # raster page does not count as the document's content.
            folio_only = PAGE_LABEL.fullmatch(text)
            if not any(character.isalnum() for character in text) or (
                folio_only and page.images.keys()
            ):
                if page.get("/Contents") is not None:
                    candidates.append(number)
                results.append(ExtractedPage(page_number=number, method="unreadable", text=""))
            else:
                native_length += len(text)
                if native_length > MAX_TEXT_CHARACTERS:
                    raise DocumentError("text_too_long", "The extracted text exceeds 100,000 characters.", 413)
                results.append(ExtractedPage(page_number=number, method="text", text=text))
    return results, candidates


def render_page(content: bytes, index: int, deadline: float) -> Image.Image:
    # PDFium is not safe to call from concurrent threads.
    if not PDFIUM_LOCK.acquire(timeout=time_remaining(deadline)):
        raise DocumentError("ocr_timeout", "Document processing timed out. Try fewer pages or paste the text.", 504)
    try:
        with pdfium.PdfDocument(content) as document:
            page = document[index]
            try:
                width, height = page.get_size()
                if not all(math.isfinite(side) and side > 0 for side in (width, height)):
                    raise ValueError("Invalid page size")
                scale = min(250 / 72, RENDER_SIDE / max(width, height), math.sqrt(RENDER_PIXELS / width / height))
                bitmap = page.render(scale=scale, fill_color=(255, 255, 255, 255))
                try:
                    return bitmap.to_pil().copy()
                finally:
                    bitmap.close()
            finally:
                page.close()
    except (ValueError, pdfium.PdfiumError, OverflowError):
        raise DocumentError("unreadable_page", "This page could not be rendered for OCR.") from None
    finally:
        PDFIUM_LOCK.release()


def extract_pdf(content: bytes) -> ExtractedDocument:
    deadline = monotonic() + DOCUMENT_TIMEOUT
    if not content:
        raise DocumentError("empty_pdf", "The uploaded PDF is empty.")
    if len(content) > MAX_PDF_BYTES:
        raise DocumentError("pdf_too_large", "Choose a PDF no larger than 5 MB.", 413)
    ensure_upload_size(content)
    if not content.lstrip().startswith(b"%PDF-"):
        raise DocumentError("invalid_pdf", "This file is not a readable PDF.")

    try:
        pages, candidates = native_pages(content, deadline)
    except DocumentError:
        raise
    except Exception:
        raise DocumentError("invalid_pdf", "The PDF could not be read. It may be corrupted.") from None

    errors = []
    scan_pages = []
    ocr_duration_ms = 0.0
    text_length = sum(len(page.text) for page in pages)
    for number in candidates:
        try:
            with render_page(content, number - 1, deadline) as image:
                low, high = image.convert("L").getextrema()
                if high - low < 8:
                    continue
                scan_pages.append(number)
                started = monotonic()
                try:
                    text = recognize(image, deadline)
                finally:
                    ocr_duration_ms += (monotonic() - started) * 1000
            if not any(character.isalnum() for character in text):
                raise DocumentError("unreadable_page", "OCR did not find readable text on this page.")
            pages[number - 1] = ExtractedPage(page_number=number, method="ocr", text=text)
        except DocumentError as error:
            pages[number - 1].issue = str(error)
            errors.append(error)
        else:
            text_length += len(text)
            if text_length > MAX_TEXT_CHARACTERS:
                raise DocumentError("text_too_long", "The extracted text exceeds 100,000 characters. Upload a shorter document.", 413)

    text = "\n\n".join(page.text for page in pages).strip()
    if not any(character.isalnum() for character in text):
        for code in ("ocr_unavailable", "ocr_timeout", "ocr_failed"):
            if error := next((error for error in errors if error.code == code), None):
                raise error
        if candidates and any(page.issue for page in pages):
            raise DocumentError("unreadable_pdf", "No readable text was found. Try a clearer scan, a text-based PDF, or paste the offer text.")
        raise DocumentError("empty_pdf", "This PDF has no readable text.")

    if len(text) > MAX_TEXT_CHARACTERS:
        raise DocumentError("text_too_long", "The extracted text exceeds 100,000 characters. Upload a shorter document.", 413)
    return ExtractedDocument(
        text=text, page_count=len(pages), pages=pages, image_only_pages=scan_pages,
        ocr_duration_ms=round(ocr_duration_ms, 3),
    )
