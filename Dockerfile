# Local runtime in a container: the API serves the built web app from web/dist.
#   docker compose up --build        (see docker-compose.yml)
# The AWS runtime does not use this image; it is packaged by `make build-lambda`.

# ---- 1. web build
FROM node:24-slim AS web
WORKDIR /src/web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

# ---- 2. python runtime
FROM python:3.12-slim AS app
COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1 \
    WIKI_RUNTIME=local \
    WIKI_DATA_DIR=/app/data \
    HF_HOME=/app/data/.cache
WORKDIR /app

# Dependencies first (cached layer), then the project itself.
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --extra local --no-dev --no-install-project
COPY app/ ./app/
RUN uv sync --frozen --extra local --no-dev
COPY --from=web /src/web/dist ./web/dist

RUN useradd --create-home --uid 10001 wiki \
    && mkdir -p /app/data \
    && chown -R wiki:wiki /app/data
USER wiki

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s \
    CMD ["/app/.venv/bin/python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health')"]
CMD ["/app/.venv/bin/uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
