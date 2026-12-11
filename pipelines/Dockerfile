FROM python:3.11-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

COPY pipelines/requirements.txt /app/pipelines/requirements.txt
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r /app/pipelines/requirements.txt

COPY backend /app/backend
COPY pipelines /app/pipelines

CMD ["python", "-m", "pipelines.local.run_pipeline"]