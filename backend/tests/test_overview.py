import pytest

from app.service import ROOT

from test_api import SEONGSU, client, evaluator  # noqa: F401

pytestmark = pytest.mark.skipif(not (ROOT / "models" / "serving.npz").exists(), reason="서비스 데이터 없음")


def test_overview_matches_single_evaluation_without_ranking(evaluator, client):  # noqa: F811
    r = client.post("/overview", json=SEONGSU).json()
    assert [x["industry"] for x in r["rows"]] == list(evaluator.industries)  # 등급순 정렬 없음
    graded = [x for x in r["rows"] if x["status"] == "graded"]
    assert graded and r["disclaimer"]
    for row in graded:
        assert row["grade"] == evaluator.evaluate(row["industry"], **SEONGSU)["grade"]
    assert not any(k in row for row in r["rows"] for k in ("probability", "score", "reasons"))


def test_overview_unknown_location_and_mall(client):  # noqa: F811
    lost = client.post("/overview", json={"address": "부산 해운대 어딘가"}).json()
    assert lost["rows"] == [] and lost["notes"]
    mall = client.post("/overview", json={"address": "성동구 성수동2가 302-4 이마트"}).json()
    assert {x["status"] for x in mall["rows"]} == {"mall"}
    assert client.post("/overview", json={}).status_code == 422
