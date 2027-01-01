# Build from the repository root: docker build -f backend/Dockerfile -t offerlens-api .
FROM python:3.13-slim-bookworm AS dependencies
ENV PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_NO_CACHE_DIR=1
WORKDIR /build
COPY backend/requirements.txt ./requirements.txt
RUN python -m venv /opt/venv \
    && /opt/venv/bin/pip install --only-binary=:all: -r requirements.txt

FROM python:3.13-slim-bookworm
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 \
    OMP_THREAD_LIMIT=1 TOKENIZERS_PARALLELISM=false \
    TESSERACT_CMD=/usr/bin/tesseract TESSERACT_LANG=eng \
    ML_ENABLED=true
RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng tesseract-ocr-osd libgomp1 passwd \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system --gid 10001 offerlens \
    && useradd --system --uid 10001 --gid offerlens --create-home offerlens
COPY --from=dependencies /opt/venv /opt/venv
WORKDIR /app
COPY --chown=10001:10001 backend/app /app/app
COPY --chown=10001:10001 backend/ml/assets/minilm /app/ml/assets/minilm
COPY --chown=10001:10001 backend/ml/artifacts/selected.joblib /app/ml/artifacts/selected.joblib
COPY --chown=10001:10001 backend/ml/artifacts/concern.joblib /app/ml/artifacts/concern.joblib
COPY --chown=10001:10001 THIRD_PARTY_LICENSES/Apache-2.0.txt /app/licenses/Apache-2.0.txt
COPY --chown=10001:10001 THIRD_PARTY_LICENSES/NOTICE.md /app/licenses/NOTICE.md
RUN python -c "from pathlib import Path; from app.services.classifier import load_classifier; assert load_classifier(Path('/app/ml/artifacts/selected.joblib'), Path('/app/ml/assets/minilm')) is not None"
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=60s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)" || exit 1
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--no-access-log", "--no-proxy-headers"]
