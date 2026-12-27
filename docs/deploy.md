# 배포

AWS EC2(시드니, t3.micro, Ubuntu 24.04, 저장 20GB)에서 실행 중(2026-12-28 확인). 

## 서버 만들기

1. AWS Budgets 알림부터 만든다.
2. 인스턴스를 만들 때 '사용자 데이터'에 `deploy/ec2-setup.sh` 를 붙여넣는다. SSH 는 내 IP, HTTP 는 전체 허용.
3. `scp` 로 `models/` 의 네 파일을 `golmok-check/models/` 에 복사한다.
4. 서버에서 `cd golmok-check && docker compose up -d --build`.

## 자동 배포

`main` 에 push → GitHub Actions(`.github/workflows/ci.yml`)가 테스트·빌드 → 서버가 2분마다 확인해서 통과한 커밋만 반영한다.
새 버전이 뜨지 않으면 이전 버전으로 되돌린다. SSH 를 외부에 열거나 GitHub 에 비밀값을 둘 필요가 없다.

- 설치(서버에서 한 번): `sudo bash deploy/install-auto-deploy.sh`
- 기록 보기: `journalctl -u golmok-deploy -n 50`
- 모델 파일은 자동으로 바뀌지 않는다. 다시 학습하면 `scp` 로 복사하고 `docker compose restart backend`.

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

서버에는 `models/` 의 네 파일만 있으면 된다. 저장소와 Docker 이미지에는 넣지 않는다.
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

1. 도메인과 HTTPS (지금은 HTTP 만)
2. 지도 타일(OpenStreetMap) 이용 정책 확인
