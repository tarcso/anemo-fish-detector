FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir uv

COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY fishreview/ ./fishreview/

EXPOSE 80
CMD ["sh", "-c", "exec /app/.venv/bin/uvicorn fishreview.main:app --host 0.0.0.0 --port ${PORT:-80}"]
