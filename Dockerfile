FROM python:3.13-slim

WORKDIR /app

# Build dependencies are needed only while Python packages are installed.
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    && rm -rf /var/lib/apt/lists/*

# Install a normal (non-editable) production package.  Copying the package
# metadata and source first keeps this layer reproducible and avoids the
# runtime image depending on an editable source path.
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir . \
    && apt-get purge -y --auto-remove gcc \
    && rm -rf /var/lib/apt/lists/*

COPY main.py sources.yaml blocked_keywords.txt ./
RUN useradd --create-home --uid 10001 appuser \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

# Probes the API (`python main.py --api`), including its database connection.
# The scheduler command serves no HTTP, so docker-compose disables this there.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/api/v1/health/ready' % os.getenv('API_PORT', '8000'), timeout=4)"

CMD ["python", "main.py"]
