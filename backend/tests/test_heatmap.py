from collections import Counter
from urllib.parse import quote

import pytest

from app.service import ROOT

from test_api import client, evaluator  # noqa: F401

pytestmark = pytest.mark.skipif(not (ROOT / "models" / "serving.npz").exists(), reason="서비스 데이터 없음")


@pytest.mark.parametrize("industry", ["커피-음료", "PC방"])  # 면적을 쓰는 업종 / 안 쓰는 업종
def test_cells_match_single_evaluation(evaluator, client, industry):  # noqa: F811
    r = client.get(f"/heatmap?industry={quote(industry)}").json()
    assert r["cells"] and r["disclaimer"]
    assert all(len(c) == 3 and c[2] in {"안정", "보통", "주의"} for c in r["cells"])
    for lat, lon, grade in r["cells"][::max(1, len(r["cells"]) // 40)]:
        single = evaluator.evaluate(industry, lat=lat, lon=lon)
        assert (single["status"], single["grade"]) == ("graded", grade), (lat, lon)


def test_only_graded_industries(client):  # noqa: F811
    assert client.get(f"/heatmap?industry={quote('편의점')}").status_code == 404
