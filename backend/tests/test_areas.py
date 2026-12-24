import numpy as np
import pytest

from app.areas import NEAR, NEED_LOT, OUTSIDE, Areas, ring_hit
from app.service import ROOT

from test_api import SEONGSU, client, evaluator  # noqa: F401

PATH = ROOT / "models" / "areas.npz"
needs_data = pytest.mark.skipif(not PATH.exists() or not (ROOT / "models" / "serving.npz").exists(),
                                reason="서비스 데이터 없음")


def test_ring_hit():
    square = np.array([[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]], dtype=float)
    assert ring_hit(square, np.array([5.0, 5.0])) == (1, 5.0)
    assert ring_hit(square, np.array([13.0, 5.0])) == (0, 3.0)


@needs_data
def test_area_lookup_and_totals():
    areas = Areas(PATH)
    ring = areas.rings[0]
    x, y = ring[0]  # 경계 위의 점은 그 상권 근처로 잡힌다
    from pyproj import Transformer
    lon, lat = Transformer.from_crs("EPSG:5181", "EPSG:4326", always_xy=True).transform(x, y)
    area, distance = areas.find(lat, lon)
    assert distance <= NEAR
    assert areas.find(37.0, 127.0) is None  # 서울 밖
    assert areas.report({"accuracy": "동 단위", "lat": lat, "lon": lon}) == {"problem": NEED_LOT}
    assert areas.report({"accuracy": "좌표", "lat": 37.0, "lon": 127.0}) == {"problem": OUTSIDE}
    j = int(areas.cube["stores"][area, :, -1].argmax())
    row, history = areas.row(area, j), areas.history(area, j)
    assert history[-1]["stores"] == row["stores"] and history[-1]["closed"] == row["closed_1y"]


@needs_data
def test_stats_attached_only_without_grade(client):  # noqa: F811
    graded = client.post("/evaluate", json={"industry": "커피-음료", **SEONGSU}).json()
    assert graded["status"] == "graded" and graded["trade_area"]
    other = client.post("/evaluate", json={"industry": "편의점", **SEONGSU}).json()
    assert other["status"] == "stats_only" and other["grade"] is None and other["trade_area"]
    listed = client.post("/overview", json=SEONGSU).json()["trade_area"]
    assert "rows" in listed or "problem" in listed
