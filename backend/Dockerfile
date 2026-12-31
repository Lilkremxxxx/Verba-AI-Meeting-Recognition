FROM python:3.11-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app

# Named volumes take their owner from these folders.
RUN useradd --create-home verba && mkdir uploads .cache && chown verba uploads .cache
USER verba

ENV PYTHONUNBUFFERED=1 \
    HF_HOME=/app/.cache/huggingface \
    STT_FALLBACK_MODEL=medium

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
