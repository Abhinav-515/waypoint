FROM node:22-slim AS frontend-build

WORKDIR /frontend

COPY frontend/package.json frontend/package-lock.json ./

RUN npm ci

COPY frontend/ ./

RUN npm run build

FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

COPY pyproject.toml /app/
COPY src /app/src
COPY README.md DEMO.md /app/

RUN python -m pip install --no-cache-dir --upgrade pip \
    && python -m pip install --no-cache-dir -e . \
    && useradd --create-home --shell /usr/sbin/nologin waypoint \
    && chown -R waypoint:waypoint /app

COPY --from=frontend-build /frontend/dist /app/frontend/dist

USER waypoint

EXPOSE 10000

CMD ["sh", "-c", "python -m uvicorn waypoint.api:app --host 0.0.0.0 --port ${PORT:-10000}"]
