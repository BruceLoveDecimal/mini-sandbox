FROM python:3.11-slim

WORKDIR /app

COPY mini-sandbox /app/mini-sandbox

ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app

WORKDIR /app/mini-sandbox

CMD ["python", "-m", "api.cli", "fs", "list"]
