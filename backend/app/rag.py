"""RAG: 평가 결과에 맞는 자료를 임베딩으로 찾고, LLM 이 그 자료만 읽고 설명을 쓴다.

자료는 두 가지다. ① 우리 점포 기록을 코드가 센 문장 ② 출처를 확인해 둔 지식 조각(knowledge.json).
등급과 숫자는 모델·코드가 정한다. LLM 에는 숫자를 말로 바꿔 넘기고, 글에 새 숫자가 있으면 버린다.
(작은 모델이 숫자와 '많다/적다'를 지어내는 것을 2026-12-28 시험에서 확인했다)
"""
import json
import logging
import re

import numpy as np

from .guide import PIECES, numbers, problems, situations

DATA_SOURCE = {"name": "골목체크 분석 (서울 열린데이터광장 인허가 2015~2023년 개업 점포)", "url": None}
PICK = {"data": 1, "guide": 3}
MIN_COUNT = 30
FIXED = {"1", "3", "300"}  # '1km', '3년', '300m'
ACTION = re.compile(r"세요[.!]?$")
MORE = re.compile(r"폐업[^.]{0,12}(높|많)")
LESS = re.compile(r"폐업[^.]{0,12}(낮|적)")
SHEET_NOTE = re.compile(r"\s*\d+번 자료[^.]*[.]?")  # 화면에는 없는 자료 번호를 말한 부분

SYSTEM = """너는 가게 평가 결과를 쉬운 한국어 해요체로 설명하는 도우미야.
'결과'와 '자료'에 있는 사실만 써. 숫자, 확률, 원인 추측, 업종 추천, 보장하는 말은 쓰지 마.
'많았어요', '적었어요', '많은 편' 같은 비교는 결과에 적힌 그대로만 옮겨. 바꾸거나 새로 만들지 마.
JSON 하나만 출력해:
{"summary": "등급과 그 근거 기록을 두 문장 이내로", "advice": [{"text": "계약 전에 직접 해 볼 일 한 문장", "source": 자료번호}]}
advice 는 2~3개야. 각 문장은 '~해 보세요.' 또는 '~확인하세요.'처럼 할 일로 끝내고, 서로 다른 자료를 근거로 해."""


def record(rows, prefix):
    closed = int(rows.sum())
    return f"{prefix} {len(rows):,}곳 중 {closed:,}곳이 3년 안에 폐업했어요."


def data_documents(ev, industry, gu):
    """이 업종(과 구)의 점포 기록을 문장으로 만든다. 30곳 미만은 만들지 않는다."""
    r = ev.records[industry]
    label = r["label"]
    groups = [("seoul", f"서울의 {industry} 기록", np.ones(len(label), bool),
               f"서울에서 2015~2023년에 문을 연 {industry}")]
    if gu:
        groups.append(("gu", f"{gu}의 {industry} 기록", r["gu"] == gu, f"{gu}에서 2015~2023년에 문을 연 {industry}"))
    low, high = np.quantile(r["same_n_open"], [1 / 3, 2 / 3])
    if high > low:
        groups += [("crowded", "같은 업종이 많던 자리의 기록", r["same_n_open"] > high,
                    f"문을 열 때 300m 안에 같은 {industry}이(가) 많은 편이던 자리의"),
                   ("sparse", "같은 업종이 적던 자리의 기록", r["same_n_open"] <= low,
                    f"문을 열 때 300m 안에 같은 {industry}이(가) 적은 편이던 자리의")]
    groups.append(("prior", "폐업 이력이 있던 주소의 기록", r["addr_prior_closed"] > 0,
                   f"이전에 폐업이 있었던 주소에 연 {industry}"))
    return [{"id": f"{key}-{industry}-{gu}", "kind": "data", "title": title,
             "text": record(label[mask], prefix), "source": DATA_SOURCE}
            for key, title, mask, prefix in groups if mask.sum() >= MIN_COUNT]


def guide_documents(result):
    tags = situations(result)
    return [{"id": p["id"], "kind": "guide", "title": p["title"], "text": p["text"], "source": p["source"]}
            for p in PIECES
            if ("industries" not in p or result["industry"] in p["industries"])
            and ("needs" not in p or p["needs"] in tags)]


def facts(result):
    """LLM 에 넘길 결과. 숫자 대신 화면의 판정 말을 쓰고, 주소·좌표·상권 이름은 넣지 않는다."""
    out = {"업종": result["industry"], "등급": result["grade"]}
    for r in result["reasons"]:
        if r["key"] == "open":
            out["300m 안의 같은 업종 수"] = r["text"]
        elif r["compare"] != "none":
            out["1km 안의 과거 기록" if r["key"] == "near" else "이 상권의 최근 1년"] = r["label"]
    if result.get("prior_closed"):
        out["같은 주소"] = "과거에 폐업한 기록이 있어요"
    return out


def question(result):
    """검색어."""
    said = " ".join(f"{k} {v}" for k, v in facts(result).items())
    return f"{result['industry']} 가게를 계약하기 전에 확인할 것. {said}"


def unit(vectors):
    a = np.asarray(vectors, float)
    return a / np.linalg.norm(a, axis=-1, keepdims=True)


class Advisor:
    def __init__(self, client):
        self.client = client
        self.vectors = {}  # 자료 문장 → 임베딩 (같은 문장은 다시 보내지 않는다)
        self.cache = {}

    def retrieve(self, query, documents):
        """질의와 뜻이 가까운 순으로, 분석 기록과 지식 조각을 정해진 수만큼 고른다."""
        texts = [f"{d['title']}. {d['text']}" for d in documents]
        new = [t for t in texts if t not in self.vectors]
        got = self.client.embed([query, *new])
        self.vectors.update(zip(new, unit(got[1:]) if new else []))
        score = np.array([self.vectors[t] for t in texts]) @ unit(got[0])
        left, picked = dict(PICK), []
        for i in np.argsort(-score):
            d = documents[i]
            if left[d["kind"]]:
                left[d["kind"]] -= 1
                picked.append(d)
        return picked

    def explain(self, ev, result):
        """{"summary", "advice"} 또는 None(AI 를 쓰지 않음)."""
        if result["status"] != "graded":
            return None
        said = facts(result)
        key = json.dumps([said, result["location"]["gu"]], ensure_ascii=False)
        if key in self.cache:
            return self.cache[key]
        if not self.client.take():
            return None
        try:
            documents = data_documents(ev, result["industry"], result["location"]["gu"]) + guide_documents(result)
            found = self.retrieve(question(result), documents)
            # 분석 기록의 숫자는 화면에 따로 보이므로 LLM 에는 지식 조각의 내용과 기록의 제목만 준다
            sheet = [{"번호": i + 1, "제목": d["title"],
                      "내용": d["text"] if d["kind"] == "guide" else "이 업종의 과거 점포 기록이에요."}
                     for i, d in enumerate(found)]
            reply = self.client.chat(SYSTEM, json.dumps({"결과": said, "자료": sheet}, ensure_ascii=False))
            answer = checked(reply, result, found)
        except Exception:  # 호출 실패·형식 오류는 AI 없이 보여 준다
            logging.getLogger(__name__).warning("AI 설명 생성 실패", exc_info=True)
            return None
        if answer:
            self.cache[key] = answer
        return answer


def wrong_direction(text, result):
    """결과에 없는 '폐업이 많다/적다'를 말했는지."""
    said = " ".join(str(v) for v in facts(result).values())
    more = result["grade"] == "주의" or "폐업이 많" in said
    less = result["grade"] == "안정" or "폐업이 적" in said
    return bool(MORE.search(text) and not more) or bool(LESS.search(text) and not less)


def usable(text, result, limit, evidence=""):
    return (isinstance(text, str) and 0 < len(text) <= limit and not problems(text, result, evidence)
            and not numbers(text) - FIXED - numbers(evidence) and not wrong_direction(text, result))


def checked(reply, result, found):
    """LLM 답에서 검증을 통과한 것만 남긴다. 요약이 걸리면 전부 버린다."""
    draft = json.loads(re.search(r"\{.*\}", reply, re.S)[0])
    summary = draft["summary"]
    if not usable(summary, result, 300):
        return None
    advice, seen = [], set()
    for item in draft["advice"][:3]:
        text, n = item.get("text"), str(item.get("source")).strip()
        text = SHEET_NOTE.sub("", text).strip() if isinstance(text, str) else None
        if not (n.isdigit() and 0 < int(n) <= len(found)):
            continue
        doc = found[int(n) - 1]
        evidence = doc["text"] if doc["kind"] == "guide" else ""
        if usable(text, result, 250, evidence) and ACTION.search(text) and text not in seen:
            seen.add(text)
            advice.append({"text": text, "title": doc["title"], "source": doc["source"]})
    return {"summary": summary, "advice": advice} if advice else None
