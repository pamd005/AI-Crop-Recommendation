FROM node:22-slim AS frontend-builder
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.11-slim
WORKDIR /app
COPY requirements-api.txt ./
RUN pip install --no-cache-dir -r requirements-api.txt
COPY krishimitra/ ./krishimitra/
COPY --from=frontend-builder /app/frontend/dist ./frontend/dist

EXPOSE 7860
CMD ["uvicorn", "krishimitra.api:app", "--host", "0.0.0.0", "--port", "7860"]
