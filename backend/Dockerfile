# ----- Builder -----
FROM python:3.11-slim AS builder

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# venv 생성
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# 요구사항 복사 + 설치
COPY requirements.txt ./
RUN pip install --upgrade pip && \
    pip install opencv-python-headless && \
    pip install --extra-index-url https://download.pytorch.org/whl/cpu -r requirements.txt

# ----- Runtime -----
FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PATH="/opt/venv/bin:$PATH"

# ultralytics/YOLO에 필요한 런타임 라이브러리 설치
RUN apt-get update && apt-get install -y \
    libgl1 \
    libglib2.0-0 \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# 빌더에서 설치한 가상환경만 복사 -> 이미지 슬림화
COPY --from=builder /opt/venv /opt/venv

# data 폴더 복사 (JSON 파일들과 pt 모델 파일)
COPY data/ ./data/

# 앱 소스 복사
COPY . .

EXPOSE 8080

# Production용 Waitress 서버 실행
CMD ["waitress-serve", "--host=0.0.0.0", "--port=8080", "app:app"]
