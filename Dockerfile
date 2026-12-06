# Lightweight reproducible Python 3.11 container for Enterprise2SQL-Bench
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    MPLBACKEND=Agg \
    PIP_NO_CACHE_DIR=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    curl \
    fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /workspace

# Install pinned runtime + dev dependencies first for layer caching
COPY requirements-lock.txt ./
RUN pip install --upgrade pip && pip install -r requirements-lock.txt

# Copy public benchmark repository files
COPY pyproject.toml LICENSE NOTICE SHA256SUMS Makefile README.md README.ja.md REPRODUCIBILITY.md ./
COPY src/ ./src/
COPY data/ ./data/
COPY assets/ ./assets/
COPY docs/ ./docs/
COPY scripts/ ./scripts/
COPY tests/ ./tests/
COPY tools/ ./tools/

RUN pip install --no-deps -e .

# Create unprivileged user for safe execution
RUN useradd -m -u 1000 benchuser && chown -R benchuser:benchuser /workspace
USER benchuser

# Verify integrity checksums at build time
RUN python3 scripts/verify_checksums.py

CMD ["pytest", "-v"]
