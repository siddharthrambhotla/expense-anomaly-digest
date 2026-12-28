FROM python:3.12-slim

# poppler-utils reads PDF receipts, tesseract reads photographs of them.
RUN apt-get update \
    && apt-get install -y --no-install-recommends poppler-utils tesseract-ocr \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
RUN useradd --create-home --uid 10001 app && mkdir -p /app/out && chown -R app /app
USER app

# The default command sends once and exits. Override with the schedule command to
# keep a container running that sends every week.
CMD ["python", "-m", "expense_digest.cli", "run", "--channel", "console"]
