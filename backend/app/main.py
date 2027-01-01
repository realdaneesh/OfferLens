from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api.company import CompanyBudget, router as company_router
from .api.health import router as health_router
from .api.offers import router as offers_router
from .config import settings
from .services.classifier import load_classifier
from .services.concern_model import load_concern_classifier
from .services.company_metadata import CompanyMetadata

@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.clause_classifier = (
        load_classifier(settings.ml_model_path, settings.ml_assets_path) if settings.ml_enabled else None
    )
    topic_model = app.state.clause_classifier
    app.state.concern_classifier = (
        load_concern_classifier(settings.concern_model_path, settings.ml_assets_path, topic_model.encoder if topic_model else None)
        if settings.ml_enabled and settings.concern_model_enabled else None
    )
    async with httpx.AsyncClient(
        trust_env=False, follow_redirects=False, timeout=httpx.Timeout(3.0),
        limits=httpx.Limits(max_connections=12, max_keepalive_connections=6),
    ) as http:
        app.state.company_budget = CompanyBudget()
        app.state.company_metadata = CompanyMetadata(http)
        yield


app = FastAPI(title="OfferLens API", version="0.3.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)
app.include_router(health_router)
app.include_router(offers_router)
app.include_router(company_router)
