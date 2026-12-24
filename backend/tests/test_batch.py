import io
from urllib.parse import quote

import pytest
from openpyxl import Workbook

from app.batch import MAX_BYTES, BatchError, match_industry, parse
from app.service import ROOT

from test_api import client, evaluator  # noqa: F401  (같은 평가기를 쓴다)

needs_data = pytest.mark.skipif(not (ROOT / "models" / "serving.npz").exists(), reason="서비스 데이터 없음")


def csv_bytes(*lines, encoding="utf-8-sig"):
    return "\n".join(lines).encode(encoding)


def xlsx_bytes(*rows):
    book = Workbook()
    for row in rows:
        book.active.append(row)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


@pytest.mark.parametrize("encoding", ["utf-8-sig", "cp949"])
def test_parse_csv_in_korean_encodings(encoding):
    rows = parse(csv_bytes("상호,지번주소,업종", "가게,성동구 성수동2가 302-4,카페", "", encoding=encoding))
    assert rows == [{"name": "가게", "address": "성동구 성수동2가 302-4", "lat": "", "lon": "",
                     "industry": "카페", "area": ""}]


def test_parse_xlsx_with_coordinates():
    rows = parse(xlsx_bytes(["이름", "위도", "경도"], ["가", 37.5446, 127.056]))
    assert (rows[0]["lat"], rows[0]["lon"], rows[0]["industry"]) == ("37.5446", "127.056", "")


@pytest.mark.parametrize("content", [
    csv_bytes("이름,업종", "가,카페"),                      # 위치 열 없음
    csv_bytes("주소"),                                      # 평가할 행 없음
    csv_bytes("주소", *["성동구 성수동2가 302-4"] * 51),     # 50행 초과
    b"PK\x03\x04 broken",
    b"\x89PNG\r\n\x1a\n\x00\x00",
    b"a" * (MAX_BYTES + 1),
])
def test_parse_rejects(content):
    with pytest.raises(BatchError):
        parse(content)


def test_exactly_50_rows_is_allowed():
    assert len(parse(csv_bytes("주소", *["x"] * 50))) == 50


def test_industry_matching_never_guesses():
    names = {"치킨전문점": 1, "커피-음료": 1, "한식음식점": 1}
    assert [match_industry(t, names) for t in ("치킨", "카페", "한식", "술집", "")] == \
        ["치킨전문점", "커피-음료", "한식음식점", None, None]


@needs_data
def test_batch_statuses_and_counts(client):  # noqa: F811
    content = csv_bytes(
        "이름,주소,위도,경도,업종,면적",
        "지번,성동구 성수동2가 302-4,,,,",
        "동만,마포구 서교동 1,,,한식,33㎡",
        "좌표,,37.5446,127.0560,편의점,",
        "부산,,35.1,129.0,,",
        "도로명,성동구 왕십리로 9999,,,,",
        "업종모름,성동구 성수동2가 302-4,,,타로카페,",
        "빈칸,,,,,",
        "이상한좌표,,abc,127,,")
    r = client.post(f"/batch?industry={quote('커피-음료')}", content=content).json()
    assert [x["row_status"] for x in r["rows"]] == ["평가됨", "대략 위치", "평가됨"] + ["미식별"] * 5
    assert (r["total"], r["evaluated"], r["unidentified"]) == (8, 3, 5)
    first, dong, coords = r["rows"][:3]
    assert first["interpreted"] == "성동구 성수동2가 302-4" and first["industry"] == "커피-음료"
    assert dong["industry"] == "한식음식점" and dong["interpreted"].endswith("(동 가운데)")
    assert coords["status"] == "stats_only" and coords["grade"] is None
    assert all(x["reason"] and x["lat"] is None for x in r["rows"][3:])
    assert r["disclaimer"]


@needs_data
def test_batch_errors(client):  # noqa: F811
    url = f"/batch?industry={quote('커피-음료')}"
    assert client.post(url, content=csv_bytes("이름", "가")).status_code == 422
    assert client.post(url, content=b"a" * (MAX_BYTES + 1)).status_code == 413
    assert client.post("/batch?industry=x", content=b"").status_code == 404
