# 골목길잡이 (golmok-check)

서울에서 가게를 열려는 사람이 위치와 업종을 넣으면, 비슷한 점포의 폐업 이력을 바탕으로
**참고용 등급**(안정·보통·주의)과 그 근거 기록을 보여 주는 웹앱입니다.

결과는 과거 기록에 근거한 참고 자료이며 결과를 보장하지 않습니다.

## 기능

- 한 곳 평가: 주소(지번·도로명) 또는 지도 클릭 + 업종 → 등급, 1km·상권·300m 기록
- 업종 바꿔 비교, 위치로 업종 보기, CSV/엑셀 일괄 평가(최대 50행), 지도 히트맵
- 표본이 적으면 "데이터 부족", 위치를 못 찾으면 "미식별"

## 모델

- 대상: 개업 후 36개월 안에 폐업했는지 (2015~2023년 개업 점포)
- LightGBM. 개업 시점에 알 수 있던 정보만 사용하고 시간 순서로 나눠 검증
- 시험 AUC 0.664 (업종 평균만 쓰는 기준선 0.582). 구분력이 높지 않아 확률 대신 등급만 보여 줍니다
- 자세한 내용: [모델 보고서](docs/model_report.md)

## 구성

React(Vite) · FastAPI · LightGBM · Docker Compose · Nginx

```
pipeline/   데이터 수집 → 정제 → 학습 → 서비스 데이터 생성
backend/    API
frontend/   화면
deploy/     Nginx 설정
docs/       데이터·모델 보고서, 배포 안내
```

## 실행

원본 데이터와 모델 파일은 저장소에 없습니다. [배포 안내](docs/deploy.md)의 "데이터 준비" 순서로 만든 뒤 실행합니다.

```
docker compose up -d --build     # http://localhost:8080
```

## 테스트

```
python -m pytest pipeline -q
cd backend && python -m pytest -q
```

백엔드 테스트는 `models/`의 파일이 있어야 합니다.

## 데이터 출처

[서울 열린데이터광장](https://data.seoul.go.kr)의 인허가 정보와 상권분석서비스(점포-상권, 영역-상권).
데이터별 번호와 이용 조건은 [데이터 보고서](docs/data_report.md)에 있습니다.
지도: © OpenStreetMap 기여자
