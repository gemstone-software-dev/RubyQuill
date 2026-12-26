# RubyQuill — multi-stage image (Docker; Podman works the same)
# Build:  docker build -t rubyquill -f Containerfile .
# Run:    docker run --rm -p 127.0.0.1:8000:8000 -v rubyquill-data:/data:Z rubyquill
#
# Runtime Python is 3.13 (not 3.14): pyoxipng publishes manylinux wheels through
# cp313 only; on 3.14 pip falls back to a Rust/maturin source build that needs
# build-essential and a large rustup download.

FROM node:26-slim AS frontend
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim AS docs
WORKDIR /src/docs
COPY docs/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY docs/ ./
RUN sphinx-build -b html . _build/html

FROM python:3.13-slim
WORKDIR /app
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app ./app
COPY --from=frontend /src/frontend/dist ./static
COPY --from=docs /src/docs/_build/html ./static/help
ENV XDG_CONFIG_HOME=/data/config \
    XDG_DATA_HOME=/data \
    XDG_CACHE_HOME=/data/cache \
    RUBYQUILL_STATIC_DIR=/app/static \
    PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--app-dir", "."]
