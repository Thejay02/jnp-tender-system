# Root Dockerfile — used for cloud deployment (Render, Railway, etc.)
# This bundles the frontend static files INTO the image, unlike the local
# docker-compose setup which mounts them as a live volume for easy editing.
FROM python:3.11-slim

WORKDIR /app

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ .
COPY frontend/ ./frontend

EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
