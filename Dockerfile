FROM python:3.13-slim AS backend
WORKDIR /app
COPY backend/requirements.txt ./backend/
RUN pip install --no-cache-dir -r backend/requirements.txt

FROM node:20-slim AS frontend
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim
WORKDIR /app
COPY --from=backend /usr/local/lib/python3.13/site-packages /usr/local/lib/python3.13/site-packages
COPY --from=backend /usr/local/bin/uvicorn /usr/local/bin/uvicorn
COPY backend/ ./backend/
COPY eval/ ./eval/
COPY --from=frontend /app/frontend/dist ./frontend/dist
RUN useradd -r -u 10001 -m splitlink && mkdir /data && chown splitlink /data
ENV DATABASE_URL=sqlite:////data/orders.db SPLITLINK_PROFILE=research PAYPAL_MODE=mock ACTIVE_LLM_PROVIDER=mock
USER splitlink
EXPOSE 8000
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]

