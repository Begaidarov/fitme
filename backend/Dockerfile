FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_SYSTEM_PYTHON=1 \
    PLAYWRIGHT_BROWSERS_PATH=/opt/ms-playwright \
    PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK=True

RUN apt-get update \
    && apt-get install -y --no-install-recommends libheif1 \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app
COPY pyproject.toml ./
RUN uv pip install --system -r pyproject.toml

# Product import extras: headless Chromium (Playwright) and PaddleOCR for size-chart photos.
# Off at runtime unless IMPORT_BROWSER_ENABLED / IMPORT_OCR_ENABLED; build with
# --build-arg IMPORT_EXTRAS=0 for a slim image without them. Kept out of pyproject/uv.lock:
# paddlex pins old versions (PyYAML==6.0.2) that would drag the whole lock down.
ARG IMPORT_EXTRAS=1
RUN if [ "$IMPORT_EXTRAS" = "1" ]; then \
        apt-get update \
        && apt-get install -y --no-install-recommends libgomp1 libgl1 libglib2.0-0 \
        && uv pip install --system -r pyproject.toml \
           "playwright>=1.66,<2" "paddlepaddle>=3.0,<4" "paddleocr>=3.8,<4" \
        && playwright install --with-deps --only-shell chromium \
        && rm -rf /var/lib/apt/lists/* /root/.cache; \
    fi

COPY . .
RUN chmod +x docker-entrypoint.sh && useradd -m fitme && mkdir -p /data/uploads \
    && chown -R fitme /data /app
USER fitme

EXPOSE 8000
ENTRYPOINT ["./docker-entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
