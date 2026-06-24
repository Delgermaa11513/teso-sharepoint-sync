FROM python:3.12-slim

# tesseract нужен для OCR фото/сканов чертежей. mon/rus/eng языковые пакеты.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        tesseract-ocr tesseract-ocr-eng tesseract-ocr-rus tesseract-ocr-mon \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY main.py .

# Интервал между проходами синка (сек). 0 = один проход и выход.
ENV SYNC_INTERVAL_SECONDS=900
CMD ["python", "-u", "main.py"]
