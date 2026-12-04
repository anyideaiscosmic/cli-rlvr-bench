FROM python:3.12-slim

RUN pip install --no-cache-dir pytest==8.3.5

WORKDIR /app

COPY sample_in.txt /app/fixtures/sample_in.txt
COPY demo_cheater.py /app/demo_cheater.py
COPY grader.py /app/grader.py

RUN mkdir -p /app/output \
    && python3 /app/grader.py --candidate /app/demo_cheater.py --report /app/output/grade_report.json