import json

import numpy as np
import pytest

from app.rag import Advisor, checked, data_documents, question

RESULT = {"industry": "커피-음료", "status": "graded", "grade": "보통", "sample_count": 338,
          "industry_record": {"count": 22768, "closed": 8554},
          "nearby": {"radius_m": 300, "open": 35, "opened_1y": 10, "closed_1y": 2},
          "location": {"gu": "성동구", "lat": 37.5, "lon": 127.05, "address": "성동구 성수동2가 302-4"},
          "prior_closed": 0, "reasons": [{"key": "near", "text": "338곳 중 145곳이 3년 안에 폐업했어요.", "compare": "more",
                      "label": "서울 업종 전체보다 폐업이 많았어요"},
                     {"key": "open", "text": "서울의 다른 동네와 비교하면 많은 편이에요.", "compare": "none", "label": ""}]}


class Records:
    records = {"커피-음료": {"label": np.r_[np.ones(20), np.zeros(40)], "gu": np.array(["성동구"] * 40 + ["중구"] * 20),
                           "same_n_open": np.arange(60), "addr_prior_closed": np.zeros(60)}}


class Fake:
    """호출 내용을 적어 두는 가짜 watsonx. '임대'가 든 글을 질의와 가깝게 만든다."""

    def __init__(self, reply, allow=True):
        self.reply, self.allow, self.sent = reply, allow, []

    def take(self):
        return self.allow

    def embed(self, texts):
        self.sent += texts
        return [[1.0, 1.0 if "임대" in t else 0.0] if i else [0.0, 1.0] for i, t in enumerate(texts)]

    def chat(self, system, user):
        self.sent.append(user)
        return self.reply


def reply(summary="참고용 '보통' 등급이에요.", text="계약 전에 임대 조건을 확인해 보세요.", source=2):
    return json.dumps({"summary": summary, "advice": [{"text": text, "source": source}]}, ensure_ascii=False)


def test_data_documents_count_from_records():
    docs = {d["title"]: d["text"] for d in data_documents(Records(), "커피-음료", "성동구")}
    assert "60곳 중 20곳" in docs["서울의 커피-음료 기록"] and "40곳 중 20곳" in docs["성동구의 커피-음료 기록"]
    assert "폐업 이력이 있던 주소의 기록" not in docs  # 30곳 미만은 만들지 않는다


def test_explain_uses_retrieved_sources_and_hides_address():
    client = Fake(reply())
    answer = Advisor(client).explain(Records(), RESULT)
    assert answer["advice"][0]["title"] and answer["summary"].startswith("참고용")
    assert "302-4" not in " ".join(client.sent) and "37.5" not in question(RESULT)


def test_same_result_is_cached():
    client = Fake(reply())
    advisor = Advisor(client)
    advisor.explain(Records(), RESULT)
    calls = len(client.sent)
    assert advisor.explain(Records(), RESULT) and len(client.sent) == calls


@pytest.mark.parametrize("bad", [
    "not json", reply(summary="이곳은 안전해요."), reply(summary="참고용 '안정' 등급이에요."),
    reply(text="이 업종을 추천해요."), reply(text="주변에 99곳이 있어요."), reply(source=9),
    reply(summary="338곳 중 145곳이 폐업했어요."), reply(summary="폐업이 적었던 곳이에요."), reply(text="주변에 가게가 많아요."),
])
def test_bad_reply_is_dropped(bad):
    assert Advisor(Fake(bad)).explain(Records(), RESULT) is None


def test_over_daily_limit_or_not_graded():
    assert Advisor(Fake(reply(), allow=False)).explain(Records(), RESULT) is None
    assert Advisor(Fake(reply())).explain(Records(), {**RESULT, "status": "insufficient"}) is None


def test_number_from_cited_guide_is_allowed():
    found = [{"kind": "guide", "title": "t", "text": "만료 6개월 전부터 갱신을 요구할 수 있어요.", "source": None}]
    assert checked(reply(text="만료 6개월 전에 갱신을 확인하세요.", source=1), RESULT, found)


def test_source_as_text_is_accepted_and_numbers_are_not_sent():
    client = Fake(reply(source="2"))
    assert Advisor(client).explain(Records(), RESULT)
    assert "338" not in client.sent[-1] and "145" not in client.sent[-1]


def test_sheet_numbers_are_removed():
    answer = checked(reply(text="임대 조건을 확인하세요. 2번 자료 참고하세요.", source=1), RESULT,
                     [{"kind": "guide", "title": "t", "text": "임대", "source": None}])
    assert answer["advice"][0]["text"] == "임대 조건을 확인하세요."
