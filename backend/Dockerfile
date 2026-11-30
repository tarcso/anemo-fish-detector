FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir uv

COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-cache --no-dev --no-install-project
COPY fishreview/ ./fishreview/
COPY scripts/fetch_model.py ./scripts/fetch_model.py
RUN python scripts/fetch_model.py /app/models/brackish-yolov8s.pt

EXPOSE 80
CMD ["sh", "-c", "exec /app/.venv/bin/uvicorn fishreview.main:app --host 0.0.0.0 --port ${PORT:-80}"]
