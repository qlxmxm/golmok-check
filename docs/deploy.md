# 배포 (준비 상태)

PC 의 Docker 에서 확인함. AWS·GitHub 연결은 아직 하지 않았다.

## 구성

```
브라우저 → web(Nginx: 화면 + /api 전달, IP 당 초당 5회, 일괄 평가는 분당 10회 제한) → backend(FastAPI, 8010, 외부 비공개)
                                                              └ ./models (읽기 전용)
```

## 데이터 준비 (PC 에서)

```
python pipeline/download.py    # 원본
python pipeline/clean.py       # 정제
python pipeline/train.py       # 모델 → models/lgbm.txt, meta.json
python pipeline/bundle.py      # 서비스 데이터 → models/serving.npz
python pipeline/areas.py       # 상권 통계 → models/areas.npz (없으면 상권 통계만 빠짐)
```

서버에는 `models/` 의 세 파일만 있으면 된다. 저장소와 Docker 이미지에는 넣지 않는다.
데이터를 갱신하면 `clean.py` 부터 다시 실행하고 `bundle.py` 를 빼먹지 않는다.

## 실행

```
docker compose up -d --build     # http://localhost:8080
docker compose down              # 끄기
```

서버에서는 `.env` 에 `WEB_PORT=80`.

## 측정값 (PC, 2026-12-23)

- 메모리: backend 약 220MB, web 약 20MB
- 이미지: backend 652MB, web 93MB

## 남은 일

1. GitHub 저장소 생성, 올리기 전에 `.gitignore` 로 빠지는 파일 확인
2. AWS: Budgets 알림 → EC2 → Docker 설치 → `models/` 복사(scp) → 실행
3. 도메인과 HTTPS (지금은 HTTP 만)
4. GitHub Actions 자동 배포
5. 지도 타일(OpenStreetMap) 이용 정책 확인
