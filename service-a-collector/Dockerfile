FROM python:3.12-slim

WORKDIR /app

# 시스템 패키지 설치 (git 포함)
RUN apt-get update && apt-get install -y \
    git \
    curl \
    && rm -rf /var/lib/apt/lists/*

# 의존성 설치 (build context = 루트 기준)
COPY service-a-collector/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# common 모듈 복사 (루트의 common/ → 컨테이너의 /app/common/)
COPY common/ ./common/

# 서비스 소스 복사
COPY service-a-collector/ .

# 데이터 디렉토리 생성
RUN mkdir -p /data /tmp/repos

# PYTHONPATH 설정 (common 모듈 인식)
ENV PYTHONPATH=/app

EXPOSE 8001

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8001"]
