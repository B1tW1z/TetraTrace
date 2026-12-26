# TetraTrace ClamAV Scan worker
FROM docker.io/library/ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive

# Retry flaky mirrors and bypass caching proxies (avoids "Hash Sum mismatch").
RUN printf 'Acquire::Retries "5";\nAcquire::http::No-Cache "true";\nAcquire::http::Pipeline-Depth "0";\n' \
    > /etc/apt/apt.conf.d/99tetratrace

# System dependencies and the tools used by this worker.
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        ca-certificates curl python3 clamav clamav-freshclam && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /openrelik

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

# Use the system Python 3.12 instead of downloading one.
ENV UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy

# Install dependencies first for better layer caching.
COPY uv.lock pyproject.toml ./
RUN uv sync --locked --no-install-project --no-dev

# Copy worker source code and install the worker.
COPY . ./
RUN uv sync --locked --no-dev

ENV PATH="/openrelik/.venv/bin:$PATH"

# Signatures live in /var/lib/clamav (a volume in compose). The entrypoint updates them
# with freshclam before the worker starts, so scans never run without a database.
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh && mkdir -p /var/lib/clamav && chown -R clamav:clamav /var/lib/clamav
ENTRYPOINT ["/entrypoint.sh"]

# Default command if not overridden by docker compose.
CMD ["celery", "--app=src.app", "worker", "--task-events", "--concurrency=1", "--loglevel=INFO", "-Q", "tetratrace-worker-clamav"]
