import asyncio
from collections.abc import AsyncGenerator, Callable

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import ValidationError
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

from ..models.analysis import AnalysisInput, AnalysisReport, ExtractedDocument
from ..config import settings
from ..services.classifier import analyse_document
from ..services.document_limits import MAX_UPLOAD_BYTES, DocumentError
from ..services.images import extract_image
from ..services.pdf import extract_pdf
from .request_body import bounded_body, media_type, request_error
from .company import client_key
from .processing import RequestBudget, WorkPool

router = APIRouter(prefix="/api", tags=["Offer analysis"])
MAX_UPLOAD_REQUEST = MAX_UPLOAD_BYTES + 64 * 1024
MAX_TEXT_REQUEST = 1_250_000
EXTRACTION_POOL = WorkPool("offer-extract", settings.extraction_workers, settings.extraction_queue)
ANALYSIS_POOL = WorkPool("offer-analyse", settings.analysis_workers, settings.analysis_queue)
REQUEST_BUDGET = RequestBudget(
    settings.api_analysis_per_minute, settings.api_upload_per_minute, settings.api_global_per_minute,
)
UPLOAD_SCHEMA = {
    "requestBody": {
        "required": True,
        "content": {
            "multipart/form-data": {
                "schema": {
                    "type": "object",
                    "required": ["file"],
                    "properties": {"file": {"type": "string", "format": "binary"}},
                }
            }
        },
    }
}


class InMemoryMultipart(MultiPartParser):
    # The whole request is bounded before parsing, so its files cannot roll
    # over to disk with this threshold.
    spool_max_size = MAX_UPLOAD_REQUEST


def busy_error() -> HTTPException:
    return HTTPException(
        503, detail={"code": "service_busy", "message": "The document service is busy. Try again shortly."},
        headers={"Retry-After": "2", "Cache-Control": "no-store"},
    )


def admit(request: Request, kind: str) -> None:
    REQUEST_BUDGET.admit(kind, client_key(request.client.host if request.client else ""))


async def upload_content(request: Request) -> bytes:
    if media_type(request) != "multipart/form-data":
        raise request_error(415, "invalid_upload", "Upload one document using the file field.")

    body = await bounded_body(request, MAX_UPLOAD_REQUEST, "Choose a file no larger than 5 MB.")

    async def stream() -> AsyncGenerator[bytes, None]:
        yield body

    try:
        form = await InMemoryMultipart(
            request.headers, stream(), max_files=1, max_fields=0
        ).parse()
    except (MultiPartException, ValueError):
        raise request_error(400, "invalid_upload", "The upload could not be read. Choose one file and try again.") from None

    try:
        file = form.get("file")
        if not isinstance(file, UploadFile):
            raise request_error(400, "invalid_upload", "Choose a file to upload.")
        return await file.read(MAX_UPLOAD_BYTES + 1)
    finally:
        await form.close()


async def process_upload(
    request: Request,
    response: Response,
    extract: Callable[[bytes], ExtractedDocument],
) -> ExtractedDocument:
    admit(request, "upload")
    if not EXTRACTION_POOL.reserve():
        raise busy_error()
    try:
        try:
            async with asyncio.timeout(10):
                content = await upload_content(request)
        except TimeoutError:
            raise request_error(408, "upload_body_timeout", "The upload took too long. Try again.") from None
    except BaseException:
        EXTRACTION_POOL.abandon()
        raise
    try:
        result = await EXTRACTION_POOL.run_reserved(extract, content, timeout=65)
    except DocumentError as error:
        raise request_error(error.status, error.code, str(error)) from None
    except TimeoutError:
        raise request_error(504, "processing_timeout", "Document processing timed out. Try a shorter document or paste its text.") from None
    except Exception:
        raise request_error(500, "processing_failed", "This document could not be processed. Try another copy or paste its text.") from None
    response.headers["Cache-Control"] = "no-store"
    response.headers["Server-Timing"] = f"ocr;dur={result.ocr_duration_ms:.2f}"
    return result


@router.post("/extract-pdf", response_model=ExtractedDocument, openapi_extra=UPLOAD_SCHEMA)
async def upload_pdf(request: Request, response: Response) -> ExtractedDocument:
    """Extract native PDF text and use OCR on scan-only pages."""
    return await process_upload(request, response, extract_pdf)


@router.post("/extract-image", response_model=ExtractedDocument, openapi_extra=UPLOAD_SCHEMA)
async def upload_image(request: Request, response: Response) -> ExtractedDocument:
    """Recognize text in a still PNG, JPEG or WebP image."""
    return await process_upload(request, response, extract_image)


@router.post(
    "/analyse-text",
    response_model=AnalysisReport,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"application/json": {"schema": AnalysisInput.model_json_schema()}},
        }
    },
)
async def analyse_offer(request: Request, response: Response) -> AnalysisReport:
    admit(request, "analysis")
    if media_type(request) != "application/json":
        raise request_error(415, "invalid_text", "Send the offer as JSON with a text field.")
    if not ANALYSIS_POOL.reserve():
        raise busy_error()
    try:
        try:
            async with asyncio.timeout(10):
                body = await bounded_body(request, MAX_TEXT_REQUEST, "Use no more than 100,000 characters.")
        except TimeoutError:
            raise request_error(408, "analysis_body_timeout", "The request took too long. Try again.") from None
        try:
            offer = AnalysisInput.model_validate_json(body)
        except ValidationError as error:
            too_long = any(issue["type"] == "string_too_long" for issue in error.errors(include_input=False))
            if too_long:
                raise request_error(413, "text_too_long", "Use no more than 100,000 characters.") from None
            raise request_error(422, "invalid_text", "Provide the offer letter or recruitment email as text.") from None
        if not offer.text.strip():
            raise request_error(422, "empty_text", "Paste an offer letter or recruitment email to analyse.")
    except BaseException:
        ANALYSIS_POOL.abandon()
        raise

    response.headers["Cache-Control"] = "no-store"
    classifier = getattr(request.app.state, "clause_classifier", None)
    concern_model = getattr(request.app.state, "concern_classifier", None)
    try:
        result = await ANALYSIS_POOL.run_reserved(
            analyse_document, offer.text, offer.page_spans, classifier, concern_model, timeout=20,
        )
    except TimeoutError:
        raise request_error(504, "analysis_timeout", "Analysis took too long. Try a shorter document.") from None
    except Exception:
        raise request_error(500, "analysis_failed", "This offer could not be analysed. Try a shorter document.") from None
    if result.model_inference_ms is not None:
        response.headers["Server-Timing"] = f"model;dur={result.model_inference_ms:.2f}"
    return result
