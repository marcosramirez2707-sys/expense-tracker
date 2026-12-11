FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    EXPENSE_DATA_PATH=/data/expenses.json

WORKDIR /app

COPY requirements-dev.txt ./
RUN pip install --no-cache-dir -r requirements-dev.txt

COPY pyproject.toml README.md ./
COPY src/ ./src/
COPY tests/ ./tests/

RUN mkdir -p /data
VOLUME ["/data"]

ENTRYPOINT ["python", "-m", "expense_tracker"]
