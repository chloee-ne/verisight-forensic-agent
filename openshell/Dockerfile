# Hardened non-root runtime image for VeriSight AI inside NVIDIA OpenShell Sandbox
FROM python:3.11-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends poppler-utils tesseract-ocr ca-certificates \
    && rm -rf /var/lib/apt/lists/*

RUN useradd --create-home --shell /bin/bash --uid 10001 verisight

WORKDIR /app
COPY agent/requirements.txt /app/agent/requirements.txt
RUN pip install --no-cache-dir -r /app/agent/requirements.txt

COPY agent /app/agent
COPY ground_truth /app/ground_truth

RUN mkdir -p /cases /artifacts && chown -R verisight:verisight /app /artifacts
USER verisight

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    MODEL_PROVIDER=nebius

ENTRYPOINT ["python3", "-m", "legal_agent"]
