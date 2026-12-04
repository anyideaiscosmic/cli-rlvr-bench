FROM python:3.12-slim

RUN pip install --no-cache-dir pytest==8.3.5

WORKDIR /app

COPY atomic_weights.json /app/data/atomic_weights.json
COPY formulas.jsonl /app/data/formulas.jsonl
COPY chem_mass.py /app/chem_mass.py

RUN mkdir -p /app/output \
    && (python3 /app/chem_mass.py --input /app/data/formulas.jsonl --weights /app/data/atomic_weights.json --output /app/output/mass_report.json || true)