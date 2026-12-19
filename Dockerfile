# ---- build the React app ----
FROM node:22-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# ---- API + static UI ----
FROM python:3.10-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DATA_DIR=/data
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY core core
COPY app app
COPY database database
COPY ingestion ingestion
COPY llm llm
COPY rag rag
COPY vectorstore vectorstore
COPY --from=web /web/dist frontend/dist

RUN useradd --create-home finsight && mkdir -p /data && chown finsight /data
USER finsight
VOLUME /data
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
