FROM node:22-alpine AS web
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci
COPY frontend .
RUN npm run build

FROM python:3.13-slim
WORKDIR /app
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app app
COPY backend/data data
COPY --from=web /web/dist site
# Small servers have a fraction of a processor. More threads only slow it down.
ENV SITE_DIR=/app/site OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
RUN useradd -m kaam && chown kaam /app
USER kaam
# Train the model now, so the app starts quickly.
RUN python -c "from app import reader; reader.train()"
EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
