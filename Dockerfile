# Use Python 3.13 slim image
FROM python:3.13-slim

# Set working directory
WORKDIR /app

# Install system dependencies
# - libmagic1: Required for python-magic MIME type detection
# - file: Provides libmagic library
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
    libmagic1 \
    file \
    && rm -rf /var/lib/apt/lists/*

# Copy uv installer script and install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

# Copy dependency files
COPY pyproject.toml uv.lock ./

# Install dependencies using uv
RUN uv sync --frozen --no-dev

# Copy application code
COPY bot.py .
COPY .env.example .

# Create volume mount point for database persistence
VOLUME ["/app/data"]

# Set environment variable for database location
ENV DATABASE_PATH=/app/data/transcriptions.db

# Run the bot
CMD ["uv", "run", "bot.py"]
