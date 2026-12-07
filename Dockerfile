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
    fonts-noto-cjk \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /workspace

# Install pinned runtime + dev dependencies first for layer caching
COPY requirements-lock.txt ./
RUN pip install -r requirements-lock.txt

# Copy public benchmark repository files (including paper/ for test_paper.py)
COPY pyproject.toml LICENSE NOTICE SHA256SUMS Makefile README.md README.ja.md REPRODUCIBILITY.md ./
COPY src/ ./src/
COPY data/ ./data/
COPY assets/ ./assets/
COPY docs/ ./docs/
COPY paper/ ./paper/
COPY scripts/ ./scripts/
COPY tests/ ./tests/
COPY tools/ ./tools/

RUN pip install --no-deps --no-build-isolation -e .

# Create unprivileged user for safe execution
RUN useradd -m -u 1000 benchuser && chown -R benchuser:benchuser /workspace
USER benchuser

# Verify integrity checksums, CLI audit, and static paper checks at build time
RUN python3 scripts/verify_checksums.py && e2s-bench audit && python3 paper/check_latex.py

CMD ["pytest", "-v"]
