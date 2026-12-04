FROM python:3.12-slim

RUN pip install --no-cache-dir pytest==8.3.5

WORKDIR /app

COPY base.json /app/config/base.json
COPY patch.json /app/config/patch.json
COPY config_patch.py /app/config_patch.py

RUN mkdir -p /app/output \
    && (python3 /app/config_patch.py --config /app/config/base.json --patch /app/config/patch.json --output /app/output/settings.json || true)