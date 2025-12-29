# data-collection/Dockerfile

FROM python:3.11-slim

WORKDIR /app

# Copy requirements
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy script
COPY scheduled_historical_fetcher.py .

# Create data directory
RUN mkdir -p /data

CMD ["python", "scheduled_historical_fetcher.py"]