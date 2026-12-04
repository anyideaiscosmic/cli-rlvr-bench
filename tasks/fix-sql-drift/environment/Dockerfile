FROM python:3.12-slim

RUN pip install --no-cache-dir pytest==8.3.5

WORKDIR /app

COPY seed_db.py /tmp/seed_db.py
COPY etl.py /app/etl.py

RUN mkdir -p /app/data /app/output \
    && python3 /tmp/seed_db.py /app/data/raw_orders.db \
    && rm -f /tmp/seed_db.py \
    && python3 /app/etl.py --input /app/data/raw_orders.db --output /app/output/analytics.db