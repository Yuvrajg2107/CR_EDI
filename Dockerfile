FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

RUN groupadd --system chainreaction \
    && useradd --system --gid chainreaction chainreaction \
    && mkdir -p /app/storage /app/backups \
    && chown chainreaction:chainreaction /app/storage /app/backups

COPY app ./app
COPY infrastructure ./infrastructure
COPY run.py .

EXPOSE 8000

USER chainreaction
CMD ["python", "run.py"]

