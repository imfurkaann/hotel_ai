# Hotel AI — Cloud Run image
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Install dependencies first so this layer is cached between builds
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# Cloud Run injects PORT (defaults to 8080). run.py is for local dev;
# in the container we start uvicorn directly against the FastAPI app.
CMD exec uvicorn backend.api.main:app --host 0.0.0.0 --port ${PORT:-8080}
