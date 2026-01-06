# Use an official lightweight Python image
FROM python:3.11-slim

# Set the working directory in the container
WORKDIR /app

# Set environment variables
# PYTHONDONTWRITEBYTECODE: Prevents Python from writing pyc files to disc
# PYTHONUNBUFFERED: Prevents Python from buffering stdout and stderr (logs appear instantly)
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    APP_ENV=production

# Install system dependencies
# libpq-dev is required for PostgreSQL (psycopg2)
# gcc is often needed for compiling python packages
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    curl \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# Copy the requirements file first to leverage Docker cache
COPY requirements.txt /app/

# Install Python dependencies with increased timeout
RUN pip install --default-timeout=300 --no-cache-dir -r requirements.txt

# Copy the application code
# We copy the local 'app' folder into the container's '/app/app' folder
COPY app /app/app

# Expose the port the app runs on
EXPOSE 8000

# Health Check
# Azure uses this to determine if the container is healthy.
# It tries to hit the /health endpoint using Python's requests module.
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
  CMD python -c "import requests; requests.get('http://localhost:8000/api/v1/health', timeout=2) or exit(1)"

# Run the application using Gunicorn (Production Process Manager)
# --workers 2: Uses 2 worker processes (Adjust based on CPU cores)
# --worker-class: Uses Uvicorn workers for high performance async support
# --timeout 120: Gives workers 2 minutes to respond (good for slow email processing)
# --bind 0.0.0.0:8000: Listen on all interfaces
CMD ["gunicorn", "app.main:app", "--workers", "2", "--worker-class", "uvicorn.workers.UvicornWorker", "--bind", "0.0.0.0:8000", "--timeout", "120", "--access-logfile", "-", "--error-logfile", "-"]