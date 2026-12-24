import pytest

from app.guide import FORBIDDEN, PIECES, batch_summary, checkpoints, make_guide, problems

RESULT = {"industry": "커피-음료", "status": "graded", "grade": "보통", "sample_count": 338,
          "nearby": {"radius_m": 300, "open": 35, "opened_1y": 10, "closed_1y": 2},
          "prior_closed": 1,
          "reasons": [{"key": "gu", "text": "2015~2023년에 연 222곳 중 101곳이 3년 안에 폐업했어요."},
                      {"key": "prior", "text": "2015~2023년에 연 90곳 중 40곳이 3년 안에 폐업했어요."}]}


def writer(summary, reasons=("222곳 중 101곳이 3년 안에 폐업했어요.", "90곳 중 40곳이 3년 안에 폐업했어요.")):
    return lambda result: {"summary": summary, "reasons": list(reasons)}


def test_good_llm_text_is_used():
    g = make_guide(RESULT, writer("참고용 '보통' 등급이고 주변에 같은 업종이 35곳 있어요."))
    assert g["generated_by"] == "llm" and g["summary"].startswith("참고용")


@pytest.mark.parametrize("bad", [
    "이곳은 안전해요.", "성공이 확실해요.", "이 업종을 추천해요.", "폐업할 확률이 낮아요.", "30% 정도예요.",
    "주변에 같은 업종이 99곳 있어요.", "참고용 '안정' 등급이에요.", "", "가" * 201,
])
def test_bad_llm_text_falls_back_to_template(bad):
    g = make_guide(RESULT, writer(bad))
    assert g["generated_by"] == "template" and "'보통' 등급" in g["summary"]


def test_broken_writer_falls_back():
    def boom(result):
        raise TimeoutError

    for broken in (boom, lambda r: {}, lambda r: "문장", writer("괜찮아요.", ["한 줄뿐"])):
        assert make_guide(RESULT, broken)["generated_by"] == "template"


def test_template_passes_its_own_rules():
    text = make_guide(RESULT)
    assert not any(problems(s, RESULT) for s in [text["summary"], *text["reasons"]])


def test_checkpoints_follow_industry_and_situation():
    ids = [c["id"] for c in checkpoints(RESULT)]
    assert ids[:3] == ["food-light-alcohol", "food-education", "food-health"]
    assert "prior-closure" in ids and len(ids) == 7
    beauty = [c["id"] for c in checkpoints({**RESULT, "industry": "미용실"})]
    assert "beauty-license" in beauty and not any(i.startswith("food") for i in beauty)
    assert checkpoints({**RESULT, "status": "unidentified"}) == []


def test_knowledge_is_complete():
    assert 20 <= len(PIECES) <= 30 and len({p["id"] for p in PIECES}) == len(PIECES)
    for p in PIECES:
        assert p["title"] and p["text"] and p["kind"] in ("industry", "situation", "common")
        assert p["source"] is None or p["source"]["name"]


def test_batch_summary():
    assert "'보통' 2곳" in batch_summary([{"grade": "보통"}, {"grade": "보통"}, {"grade": None}])
    assert "없어요" in batch_summary([{"grade": None}])
