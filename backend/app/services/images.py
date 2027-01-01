from io import BytesIO
from time import monotonic

from PIL import Image, UnidentifiedImageError

from ..models.analysis import MAX_TEXT_CHARACTERS, ExtractedDocument, ExtractedPage
from .document_limits import (
    DOCUMENT_TIMEOUT,
    MAX_IMAGE_PIXELS,
    MAX_IMAGE_SIDE,
    DocumentError,
    ensure_upload_size,
    time_remaining,
)
from .ocr import recognize

IMAGE_FORMATS = {"PNG", "JPEG", "WEBP"}


def extract_image(content: bytes) -> ExtractedDocument:
    deadline = monotonic() + DOCUMENT_TIMEOUT
    ensure_upload_size(content)

    try:
        with Image.open(BytesIO(content), formats=tuple(IMAGE_FORMATS)) as image:
            width, height = image.size
            if max(width, height) > MAX_IMAGE_SIDE or width * height > MAX_IMAGE_PIXELS:
                raise DocumentError("image_too_large", "Choose an image up to 24 megapixels and 10,000 pixels on either side.", 413)
            if getattr(image, "is_animated", False):
                raise DocumentError("invalid_image", "Choose a still PNG, JPEG or WebP image.")
            image.load()
            time_remaining(deadline)
            started = monotonic()
            text = recognize(image, deadline)
            ocr_duration_ms = (monotonic() - started) * 1000
    except Image.DecompressionBombError:
        raise DocumentError("image_too_large", "Choose an image up to 24 megapixels and 10,000 pixels on either side.", 413) from None
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError):
        raise DocumentError("invalid_image", "This image could not be opened. Choose a valid PNG, JPEG or WebP file.") from None

    if not any(character.isalnum() for character in text):
        raise DocumentError("unreadable_image", "OCR did not find readable text. Try a sharper, well-lit image or paste the offer text.")
    if len(text) > MAX_TEXT_CHARACTERS:
        raise DocumentError("text_too_long", "The extracted text exceeds 100,000 characters.", 413)
    return ExtractedDocument(
        text=text, page_count=1, image_only_pages=[1],
        pages=[ExtractedPage(page_number=1, method="ocr", text=text)],
        ocr_duration_ms=round(ocr_duration_ms, 3),
    )
