FROM python:3.12-slim

RUN pip install --no-cache-dir pytest==8.3.5

WORKDIR /app

COPY sensor_readings.csv /app/data/sensor_readings.csv
COPY clean_pipeline.py /app/clean_pipeline.py

RUN mkdir -p /app/output \
    && (python3 /app/clean_pipeline.py --input /app/data/sensor_readings.csv --output /app/output/cleaned_sensors.csv || true)