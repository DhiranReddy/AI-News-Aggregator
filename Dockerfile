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

CMD ["python", "main.py"]
