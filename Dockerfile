# syntax=docker/dockerfile:1.7
# Placement API (FastAPI). Build: docker build -t placement-api .

FROM python:3.12-slim AS build
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /build
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip wheel --wheel-dir /wheels .

FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PLACEMENT_ITEM_BANK_DIR=/app/data/item_bank \
    PLACEMENT_AUDIO_DIR=/app/data/audio \
    PLACEMENT_KEY_FILE=/app/runtime/secret.key \
    PLACEMENT_DATABASE_URL=sqlite:////app/runtime/placement.db
RUN useradd --system --uid 10001 --create-home --home-dir /app app
WORKDIR /app
COPY --from=build /wheels /wheels
RUN pip install --no-index --find-links=/wheels placement && rm -rf /wheels
COPY --chown=app:app data/item_bank ./data/item_bank
COPY --chown=app:app data/audio ./data/audio
RUN mkdir -p /app/runtime && chown app:app /app/runtime
USER app
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=2).status == 200 else 1)"
CMD ["placement-api", "serve", "--host", "0.0.0.0", "--port", "8000"]
