# FROM: choose the starting image (official Python 3.12, compact "slim" variant).
FROM python:3.12-slim

# LABEL: describe the image.
LABEL description="HPI Agents Practice - Expense Tracker CLI"

# ENV: environment variables. EXPENSE_DATA_PATH stores the data in the /data volume (AC-07).
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    EXPENSE_DATA_PATH=/data/expenses.json

# WORKDIR: set the working folder inside the image.
WORKDIR /app

# COPY + RUN: install the test tool (pytest) during the build, so tests can run in Docker.
COPY requirements-dev.txt ./
RUN pip install --no-cache-dir -r requirements-dev.txt

# COPY: add our application code and its tests.
COPY pyproject.toml README.md ./
COPY src/ ./src/
COPY tests/ ./tests/

# RUN + VOLUME: create the data folder and mark it as persistent storage.
RUN mkdir -p /data
VOLUME ["/data"]

# No EXPOSE: this is a command-line application, not a server, so it uses no port.

# ENTRYPOINT + CMD: every container runs the CLI. CMD holds the default arguments
# (--help); any arguments after the image name in "docker run" replace them.
ENTRYPOINT ["python", "-m", "expense_tracker"]
CMD ["--help"]
