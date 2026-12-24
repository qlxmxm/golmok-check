# 빌드 위치는 저장소 루트: docker compose build
FROM python:3.10-slim
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
WORKDIR /srv
COPY backend/requirements-server.txt .
RUN pip install --no-cache-dir -r requirements-server.txt
COPY backend/app backend/app
COPY pipeline/*.py pipeline/industries.csv pipeline/
# 모델·서비스 데이터는 이미지에 넣지 않고 /srv/models 에 붙인다
ENV PYTHONUNBUFFERED=1 OMP_NUM_THREADS=1
RUN useradd --system app
USER app
EXPOSE 8010
CMD ["uvicorn", "app.main:app", "--app-dir", "backend", "--host", "0.0.0.0", "--port", "8010"]
