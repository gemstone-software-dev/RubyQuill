# RubyQuill — multi-stage image (Docker; Podman works the same)
# Build:  docker build -t rubyquill -f Containerfile .
# Run:    docker run --rm -p 127.0.0.1:8000:8000 -v rubyquill-data:/data:Z rubyquill

FROM node:26-slim AS frontend
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.15-slim AS docs
WORKDIR /src/docs
COPY docs/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY docs/ ./
RUN sphinx-build -b html . _build/html

FROM python:3.15-slim AS runtime
WORKDIR /app
COPY backend/requirements.txt ./
# Spylls also installs Russian and Swedish dictionaries. RubyQuill does not use
# them and they come without license texts, so remove them in the same layer.
RUN pip install --no-cache-dir -r requirements.txt \
    && data="$(python -c 'import pathlib, spylls; print(pathlib.Path(spylls.__file__).parent / "hunspell" / "data")')" \
    && test -f "$data/en/en_US.dic" \
    && rm -rf "$data/ru" "$data/sv"

# Runs in the runtime image so the texts match exactly what ships.
FROM runtime AS licenses
WORKDIR /src
COPY LICENSE THIRD_PARTY.md ./
COPY licenses/ ./licenses/
COPY scripts/collect_licenses.py ./scripts/
COPY backend/app/compile/icc/NOTICE ./backend/app/compile/icc/
COPY frontend/src/icons/NOTICE ./frontend/src/icons/
COPY frontend/public/fonts/core/NOTICE frontend/public/fonts/core/*.txt ./frontend/public/fonts/core/
COPY --from=frontend /src/frontend/dist/.vite/license.json ./frontend/dist/.vite/
COPY --from=frontend /src/frontend/node_modules ./frontend/node_modules
RUN python scripts/collect_licenses.py --out /licenses

FROM runtime
COPY backend/app ./app
COPY --from=frontend /src/frontend/dist ./static
COPY --from=docs /src/docs/_build/html ./static/help
COPY --from=licenses /licenses ./static/licenses
ENV XDG_CONFIG_HOME=/data/config \
    XDG_DATA_HOME=/data \
    XDG_CACHE_HOME=/data/cache \
    RUBYQUILL_STATIC_DIR=/app/static \
    PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--app-dir", "."]
