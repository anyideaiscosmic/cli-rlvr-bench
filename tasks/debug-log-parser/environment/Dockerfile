FROM python:3.12-slim

RUN pip install --no-cache-dir pytest==8.3.5

WORKDIR /app

COPY seed_logs.py /tmp/seed_logs.py
COPY parse_logs.py /app/parse_logs.py

RUN mkdir -p /app/logs /app/output \
    && python3 /tmp/seed_logs.py /app/logs \
    && rm -f /tmp/seed_logs.py \
    && (python3 /app/parse_logs.py --input-dir /app/logs --output /app/output/summary.json || true)