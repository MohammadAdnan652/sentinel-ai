FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    SENTINEL_DATA_DIR=/data SENTINEL_MODEL_DIR=/app/models SENTINEL_LOG_FORMAT=json
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY LICENSE .
COPY sentinel ./sentinel
# The models (about 220 MB) go into the image, so the container needs no internet access to start.
RUN HF_HOME=/tmp/hf python -m sentinel download-models && rm -rf /tmp/hf \
    && useradd --system --uid 10001 sentinel \
    && mkdir /data && chown sentinel /data

USER sentinel
VOLUME /data
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/readyz', timeout=4)"]
CMD ["python", "-m", "sentinel", "serve", "--host", "0.0.0.0", "--port", "8000"]
