FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng && rm -rf /var/lib/apt/lists/*
WORKDIR /srv
COPY server.py .
COPY app ./app
EXPOSE 80
CMD ["python", "server.py"]
