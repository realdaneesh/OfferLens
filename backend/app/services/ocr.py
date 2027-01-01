import os
import shutil
from pathlib import Path

import pytesseract
from PIL import Image, ImageOps

from ..config import settings
from .document_limits import DocumentError, PAGE_OCR_TIMEOUT, time_remaining


def unavailable() -> DocumentError:
    return DocumentError(
        "ocr_unavailable",
        "OCR is unavailable on this server. Install Tesseract and its language data, or paste the offer text.",
        503,
    )


def find_tesseract() -> str:
    if settings.tesseract_cmd:
        configured = shutil.which(str(settings.tesseract_cmd))
        if configured:
            return configured
        raise unavailable()
    if executable := shutil.which("tesseract"):
        return executable
    if os.name == "nt":
        for parent in (
            os.getenv("ProgramFiles"),
            os.getenv("ProgramFiles(x86)"),
            os.path.join(os.getenv("LOCALAPPDATA", ""), "Programs") if os.getenv("LOCALAPPDATA") else None,
        ):
            if parent and (candidate := Path(parent) / "Tesseract-OCR" / "tesseract.exe").is_file():
                return str(candidate)
    raise unavailable()


def preprocess(image: Image.Image) -> Image.Image:
    oriented = ImageOps.exif_transpose(image)
    if "A" in oriented.getbands() or "transparency" in oriented.info:
        rgba = oriented.convert("RGBA")
        white = Image.new("RGB", rgba.size, "white")
        white.paste(rgba, mask=rgba.getchannel("A"))
        oriented = white
    gray = ImageOps.autocontrast(ImageOps.grayscale(oriented), cutoff=1)
    longest = max(gray.size)
    scale = min(2.0, 1800 / longest) if longest < 1800 else min(1.0, 3400 / longest)
    if scale != 1.0:
        gray = gray.resize(tuple(max(1, round(side * scale)) for side in gray.size), Image.Resampling.LANCZOS)
    return gray


def recognize(image: Image.Image, deadline: float) -> str:
    time_remaining(deadline)
    gray = preprocess(image)
    low, high = gray.getextrema()
    if high - low < 8:
        return ""

    # All requests in this process share one configured executable.
    pytesseract.pytesseract.tesseract_cmd = find_tesseract()
    try:
        # OSD is best effort. Sparse pages and installations without osd data
        # fall back to the orientation from the PDF or image metadata.
        try:
            orientation = pytesseract.image_to_osd(
                gray, output_type=pytesseract.Output.DICT,
                timeout=min(3.0, time_remaining(deadline)),
            )
        except (pytesseract.TesseractError, RuntimeError, ValueError):
            orientation = {}
        rotation = orientation.get("rotate")
        if rotation in (90, 180, 270) and orientation.get("orientation_conf", 0) >= 5:
            gray = gray.rotate(-rotation, expand=True, fillcolor=255)

        return pytesseract.image_to_string(
            gray,
            lang=settings.tesseract_lang,
            config="--psm 3",
            timeout=min(PAGE_OCR_TIMEOUT, time_remaining(deadline)),
        ).strip()
    except pytesseract.TesseractNotFoundError:
        raise unavailable() from None
    except pytesseract.TesseractError as error:
        # Tesseract stderr can contain OCR output. Use it only to classify the
        # failure, and never include it in application logs or API responses.
        diagnostic = error.message.lower()
        if "traineddata" in diagnostic or "language" in diagnostic or error.status in (126, 127, 193):
            raise unavailable() from None
        raise DocumentError("ocr_failed", "OCR could not read this page. Try a clearer image or paste the text.") from None
    except OSError:
        raise unavailable() from None
    except RuntimeError:
        raise DocumentError(
            "ocr_timeout", "OCR timed out. Try fewer pages, a clearer image, or paste the text.", 504
        ) from None
