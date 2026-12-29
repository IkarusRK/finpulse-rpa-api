FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src

WORKDIR /app

COPY pyproject.toml requirements.txt ./
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

COPY src ./src
COPY migrations ./migrations

RUN mkdir -p /app/artifacts/reports /app/artifacts/screenshots

EXPOSE 8000

CMD ["uvicorn", "finpulse.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
