"""실제 데이터·모델이 있어야 도는 테스트 (없으면 건너뜀)."""
import re

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.service import ROOT, Evaluator, address_keys, count_near

pytestmark = pytest.mark.skipif(not (ROOT / "models" / "serving.npz").exists(),
                                reason="서비스 데이터 없음 (python pipeline/bundle.py)")


@pytest.fixture(scope="module")
def evaluator():
    return Evaluator()


@pytest.fixture(scope="module")
def client(evaluator):
    with TestClient(create_app(load=lambda: evaluator)) as c:
        yield c


def post(client, **body):
    return client.post("/evaluate", json=body)


SEONGSU = {"lat": 37.5446, "lon": 127.0560}


def test_address_keys():
    assert address_keys("서울특별시 성동구 행당동 4-0 (지상2층)") == ("성동구 행당동 4", "성동구 행당동")
    assert address_keys("성동구 성수동2가") == (None, "성동구 성수동2가")
    assert address_keys("아무 말") == (None, None)


def test_graded_response_has_no_probability(client):
    r = post(client, industry="커피-음료", **SEONGSU).json()
    assert r["status"] == "graded" and r["grade"] in {"안정", "보통", "주의"}
    assert len(r["reasons"]) == 3 and r["sample_count"] >= 30 and r["disclaimer"]
    assert not any(re.search(r"prob|score|확률", k) for k in r)
    assert "%" not in str(r["reasons"])
    near, trade, open_ = r["reasons"]
    assert [near["key"], trade["key"], open_["key"]] == ["near", "trade", "open"]
    assert 0 <= near["closed"] <= near["count"] <= near["total_count"] and f"{near['count']:,}곳" in near["text"]
    assert f"같은 업종 {r['nearby']['open']}곳" in open_["title"] and 0 <= open_["fill"] <= 1
    assert open_["compare"] == "none" and any(w in open_["text"] for w in ("적은 편", "보통", "많은 편"))
    assert trade["compare"] in ("more", "less", "similar", "none") and trade["text"]


def test_stats_only_mall_and_unidentified(client):
    assert post(client, industry="게스트하우스", **SEONGSU).json()["status"] == "stats_only"
    assert post(client, industry="편의점", **SEONGSU).json()["grade"] is None
    assert post(client, industry="커피-음료", lat=37.5446, lon=127.0560,
                address="성동구 성수동2가 이마트 1층").json()["status"] == "mall"
    assert post(client, industry="커피-음료", address="부산 해운대 어딘가").json()["status"] == "unidentified"
    assert post(client, industry="커피-음료", lat=35.1, lon=129.0).json()["status"] == "unidentified"


def test_bad_requests(client):
    assert post(client, industry="커피-음료").status_code == 422
    assert post(client, industry="커피-음료", lat=37.5).status_code == 422
    assert post(client, industry="없는업종", **SEONGSU).status_code == 404


def test_service_features_match_training(evaluator):
    """서비스의 주변 점포 계산이 학습 표본의 값과 같아야 한다."""
    cohort = pd.read_csv(ROOT / "data" / "processed" / "cohort.csv.gz", parse_dates=["open"])
    for name, rows in cohort.groupby("industry").sample(3, random_state=0).groupby("industry"):
        for prefix, index in (("same", evaluator.industry_index[name]), ("all", evaluator.density_index)):
            got = count_near(rows, index)
            expected = rows[[f"{prefix}_{c}" for c in got.columns]]
            assert (got.to_numpy() == expected.to_numpy()).all(), (name, prefix)


def test_dong_level_address_does_not_claim_address_history(client):
    r = post(client, industry="커피-음료", address="마포구 서교동 1").json()
    assert r["location"]["accuracy"] == "동 단위"
    assert not any(x["key"] == "prior" for x in r["reasons"])


def test_short_address_finds_history_of_same_address(evaluator):
    """시 이름을 빼고 써도 원본 주소의 폐업 이력과 같은 수가 나와야 한다."""
    density = pd.read_csv(ROOT / "data" / "processed" / "density.csv.gz",
                          usecols=["지번주소", "status", "end"], low_memory=False)
    closed = density[(density.status == "closed") & density.end.notna()]
    full = closed["지번주소"].value_counts().index[0]
    short = full.replace("서울특별시 ", "")
    assert evaluator.prior_closures(short) == evaluator.prior_closures(full) >= (closed["지번주소"] == full).sum()


def test_unused_area_is_reported_not_shown_as_reason(evaluator, client):
    name = next(n for n in evaluator.meta["graded_industries"] if n not in evaluator.meta["area_pool"])
    xy = evaluator.samples[name]
    lon, lat = evaluator.to_degree.transform(*xy[0])
    for x, y in xy:  # 표본이 충분한 위치를 찾는다
        lon, lat = evaluator.to_degree.transform(x, y)
        r = post(client, industry=name, lat=float(lat), lon=float(lon), area=40).json()
        if r["status"] == "graded":
            break
    assert r["status"] == "graded"
    assert any("면적은 반영하지 않았어요" in n for n in r["notes"])
    assert not any(x["key"] == "area" for x in r["reasons"])


def test_nearest_address_only_when_close(client):
    near = client.post("/address", json={"lat": 37.5443, "lon": 127.0557}).json()
    assert near["address"].startswith("성동구 ") and 0 <= near["distance_m"] <= 50
    river = client.post("/address", json={"lat": 37.5172, "lon": 126.9950}).json()
    assert river == {"address": None, "distance_m": None}
