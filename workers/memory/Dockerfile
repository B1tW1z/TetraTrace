# TetraTrace memory analysis worker
FROM docker.io/library/ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive

# Retry flaky mirrors and bypass caching proxies (avoids "Hash Sum mismatch").
RUN printf 'Acquire::Retries "5";\nAcquire::http::No-Cache "true";\nAcquire::http::Pipeline-Depth "0";\n' \
    > /etc/apt/apt.conf.d/99tetratrace

# System dependencies and the forensic tool used by this worker.
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        ca-certificates \
        curl \
        build-essential \
        python3-dev && \
    rm -rf /var/lib/apt/lists/*

# Configure debugging
ARG OPENRELIK_PYDEBUG
ENV OPENRELIK_PYDEBUG=${OPENRELIK_PYDEBUG:-0}
ARG OPENRELIK_PYDEBUG_PORT
ENV OPENRELIK_PYDEBUG_PORT=${OPENRELIK_PYDEBUG_PORT:-5678}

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

# Volatility saves downloaded Windows symbols (and reads Linux/macOS ISF files)
# inside its package. Move that folder to a fixed path so compose can keep it in a
# volume: symbols then survive rebuilds, and ISF files can be copied in.
RUN SYM="$(python -c 'import volatility3.symbols as s; print(s.__path__[0])')" && \
    mkdir -p /var/lib/tetratrace && \
    mv "$SYM" /var/lib/tetratrace/vol3-symbols && \
    ln -s /var/lib/tetratrace/vol3-symbols "$SYM"

# Default command if not overridden by docker compose.
CMD ["celery", "--app=src.app", "worker", "--task-events", "--concurrency=1", "--loglevel=INFO", "-Q", "tetratrace-worker-memory"]
