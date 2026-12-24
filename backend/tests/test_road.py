import pandas as pd
import pytest

from app.service import ROOT
from bundle import road_key

from test_api import client, evaluator  # noqa: F401

DENSITY = ROOT / "data" / "processed" / "density.csv.gz"


@pytest.mark.parametrize("address, key", [
    ("서울특별시 성동구 왕십리로 115, 1층 (성수동1가)", "성동구 왕십리로 115"),
    ("성동구 아차산로7길 12-3", "성동구 아차산로7길 12-3"),
    ("성동구 아차산로 7길 12", "성동구 아차산로7길 12"),
    ("강남구 테헤란로 지하 101", "강남구 테헤란로 101"),
    ("종로구 종로 1", "종로구 종로 1"),
    ("중구 을지로3가 12", None),
    ("성동구 왕십리로", None),
])
def test_road_key(address, key):
    assert road_key(address) == key


@pytest.mark.skipif(not DENSITY.exists() or not (ROOT / "models" / "serving.npz").exists(), reason="서비스 데이터 없음")
def test_road_address_is_located(client):  # noqa: F811
    d = pd.read_csv(DENSITY, usecols=["x", "y", "도로명주소"], nrows=5000).dropna()
    address = next(a for a in d["도로명주소"] if road_key(a))
    r = client.post("/evaluate", json={"industry": "커피-음료", "address": address}).json()
    assert r["location"]["accuracy"] == "도로명" and r["location"]["address"] == road_key(address)
    assert not any(x["key"] == "prior" for x in r["reasons"])
    # 없는 건물 번호는 추측하지 않고, 괄호의 동이 있으면 동 단위로만 쓴다
    lost = client.post("/evaluate", json={"industry": "커피-음료", "address": "성동구 왕십리로 9999"}).json()
    assert lost["status"] == "unidentified"
    dong = client.post("/evaluate", json={"industry": "커피-음료",
                                          "address": "서울특별시 성동구 왕십리로 9999 (성수동1가)"}).json()
    assert dong["location"]["accuracy"] == "동 단위"
