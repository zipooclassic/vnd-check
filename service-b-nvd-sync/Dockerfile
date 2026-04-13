FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y curl && rm -rf /var/lib/apt/lists/*

COPY service-b-nvd-sync/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# common 모듈 복사
COPY common/ ./common/

COPY service-b-nvd-sync/ .

RUN mkdir -p /data

ENV PYTHONPATH=/app

EXPOSE 8002

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8002"]
