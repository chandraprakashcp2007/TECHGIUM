# Built from the project root: docker build -f deploy/Dockerfile -t healthhalo .
# Holds the fitted models and the prepared CC BY 4.0 dataset. Holds no secrets and no speech models.
FROM ghcr.io/astral-sh/uv:0.13.9 AS uv
FROM python:3.13-slim
COPY --from=uv /uv /bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project --no-cache
COPY healthhalo healthhalo
COPY config config
COPY docs docs
COPY data/registry data/registry
COPY data/processed data/processed
COPY artifacts artifacts
RUN uv sync --frozen --no-dev --no-cache \
    && useradd --create-home --uid 10001 app \
    && mkdir -p data/app && chown app data/app
USER app
ENV HEALTHHALO_DATA_DIR=/app/data/app HEALTHHALO_MODE=production HEALTHHALO_LOG_STDOUT=1
VOLUME /app/data/app
EXPOSE 8765
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s CMD [".venv/bin/python", "-c", "import os, urllib.request as u; u.urlopen(f\"http://127.0.0.1:{os.environ.get('PORT', 8765)}/api/health\", timeout=4)"]
# Python runs as the main process, so it receives the stop signal and closes the database cleanly.
CMD [".venv/bin/python", "-m", "healthhalo", "serve", "--host", "0.0.0.0"]
