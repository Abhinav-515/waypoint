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

USER waypoint

EXPOSE 8000

CMD ["python", "-m", "uvicorn", "waypoint.api:app", "--host", "0.0.0.0", "--port", "8000"]
