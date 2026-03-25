# ══════════════════════════════════════════════════════════════
# Dockerfile — ReelGenie
# Multi-stage build for smallest possible image size
# Python 3.12 slim — no unnecessary OS packages
# ══════════════════════════════════════════════════════════════

# ── Stage 1: Builder ──────────────────────────────────────────
# Install dependencies in a separate stage so the final image
# doesn't contain pip cache, build tools, or compiler files
FROM python:3.12-slim AS builder

WORKDIR /build

# Install only what's needed to compile Python packages
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    g++ \
    default-libmysqlclient-dev \
    pkg-config \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first — Docker caches this layer
# Only re-runs pip install if requirements.txt changes
COPY requirements.txt .

# Install into a prefix directory we'll copy to final stage
RUN pip install --upgrade pip --quiet && \
    pip install --prefix=/install --no-cache-dir -r requirements.txt


# ── Stage 2: Final image ──────────────────────────────────────
FROM python:3.12-slim

WORKDIR /app

# Runtime system dependencies only (no build tools)
RUN apt-get update && apt-get install -y --no-install-recommends \
    default-libmysqlclient-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy installed Python packages from builder stage
COPY --from=builder /install /usr/local

# Create non-root user for security
RUN groupadd -r reelgenie && useradd -r -g reelgenie -d /app reelgenie

# Copy application code
COPY --chown=reelgenie:reelgenie . .

# Streamlit config — headless, no telemetry, correct port
RUN mkdir -p /app/.streamlit && \
    printf '[server]\nheadless = true\nport = 8501\naddress = "0.0.0.0"\nenableCORS = false\nenableXsrfProtection = false\n\n[browser]\ngatherUsageStats = false\n\n[theme]\nbase = "dark"\n' \
    > /app/.streamlit/config.toml && \
    chown -R reelgenie:reelgenie /app/.streamlit

# Session temp dir
RUN mkdir -p /tmp/reelgenie_sessions && \
    chown reelgenie:reelgenie /tmp/reelgenie_sessions

# Switch to non-root user
USER reelgenie

# Health check — verifies Streamlit is running
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD curl -f http://localhost:8501/_stcore/health || exit 1

EXPOSE 8501

ENTRYPOINT ["streamlit", "run", "app.py", \
            "--server.port=8501", \
            "--server.address=0.0.0.0", \
            "--server.headless=true", \
            "--browser.gatherUsageStats=false"]
