"""안내 문장. 등급·숫자는 모델과 코드가 정하고, 여기서는 그 결과를 말로 옮긴다.

여기는 AI 없이 만드는 기본 문장이다(템플릿 + 규칙으로 고른 지식 조각). AI 설명은 rag.py 가 만들고,
그 글의 검증(problems)도 여기 규칙을 쓴다.
"""
import json
import re
from pathlib import Path

import numpy as np

from .service import to_grade

PIECES = json.loads((Path(__file__).with_name("knowledge.json")).read_text(encoding="utf-8"))
LIMITS = {"industry": 3, "situation": 2, "common": 2}
COMPETITION = 10  # 반경 300m 안의 같은 업종이 이만큼 이상이면 둘러보기를 권한다

FORBIDDEN = re.compile(r"보장|확실|확률|반드시|무조건|틀림없|추천|성공|안전(?!시설|교육|관리|점검|기준)|%|퍼센트")
NUMBER = re.compile(r"\d+(?:\.\d+)?")
GRADE_CLAIM = re.compile(r"(안정|보통|주의)['’\"”]?\s*등급")


def situations(result):
    tags = {result["status"]}
    if result.get("prior_closed"):
        tags.add("prior")
    if result["status"] == "graded" and result["nearby"] and result["nearby"]["open"] >= COMPETITION:
        tags.add("competition")
    return tags


def checkpoints(result):
    """업종 → 지금 상황 → 공통 순으로 고른다. 위치를 모르면 아무것도 고르지 않는다."""
    if result["status"] == "unidentified":
        return []
    tags, left, picked = situations(result), dict(LIMITS), []
    for p in PIECES:
        if "industries" in p and result["industry"] not in p["industries"]:
            continue
        if "needs" in p and p["needs"] not in tags:
            continue
        if left[p["kind"]]:
            left[p["kind"]] -= 1
            picked.append({"id": p["id"], "title": p["title"], "text": p["text"], "source": p["source"]})
    return picked


def template(result):
    status, industry = result["status"], result["industry"]
    if status == "graded":
        grade = result["grade"]
        summary = f"이 위치에서 {industry} 업종은 참고용 '{grade}' 등급이에요."
        first = result["reasons"][0]
        if first.get("total_count"):
            # 등급은 업종 자체의 영향이 크다. 업종 전체 기록을 함께 말한다
            base = str(to_grade(np.array([first["total_closed"] / first["total_count"]]))[0])
            record = (f"{industry} 업종은 서울 전체 {first['total_count']:,}곳 중 {first['total_closed']:,}곳이 "
                      f"3년 안에 폐업해, 업종만 보면 '{base}' 수준이에요.")
            tail = (f"이 위치도 참고용 '{grade}' 등급이에요." if base == grade
                    else f"이 위치의 조건을 함께 계산하면 참고용 '{grade}' 등급이에요.")
            summary = f"{record} {tail}"
    else:
        summary = {"insufficient": f"비슷한 점포가 적어 이 위치의 {industry} 등급은 내지 않았어요.",
                   "stats_only": f"{industry} 업종은 등급 없이 주변 현황만 보여 드려요.",
                   "mall": "백화점·마트·몰 입점 위치는 등급을 내지 않아요.",
                   "unidentified": "위치를 확인하지 못해 평가하지 않았어요."}[status]
    return {"summary": summary, "reasons": [r["text"] for r in result["reasons"]]}


def numbers(value):
    """글에 나오는 숫자. '22,768' 과 22768 을 같게 본다."""
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    return set(NUMBER.findall(re.sub(r"(?<=\d),(?=\d{3})", "", text)))


def problems(text, result, evidence=""):
    """LLM 이 쓴 문장을 쓰면 안 되는 이유. 비어 있으면 통과. evidence 는 근거로 준 자료 문장."""
    found = []
    if m := FORBIDDEN.search(text):
        found.append(f"금지 표현: {m[0]}")
    # 결과와 근거 자료에 있는 숫자만 말할 수 있다 ('1km', '3년', '300m' 포함)
    allowed = numbers([result["industry"], result["reasons"], result["nearby"], result["sample_count"],
                       result.get("industry_record"), evidence]) | {"1", "3", "300"}
    if extra := numbers(text) - allowed:
        found.append(f"결과에 없는 숫자: {', '.join(sorted(extra))}")
    if any(g != result["grade"] for g in GRADE_CLAIM.findall(text)):
        found.append("결과와 다른 등급")
    return found


def make_guide(result):
    return {**template(result), "checkpoints": checkpoints(result), "generated_by": "template"}


def batch_summary(rows):
    graded = [r["grade"] for r in rows if r["grade"]]
    if not graded:
        return "등급이 나온 곳이 없어요. 행별 결과의 이유를 확인해 주세요."
    counts = ", ".join(f"'{g}' {graded.count(g)}곳" for g in ("안정", "보통", "주의") if g in graded)
    return f"등급이 나온 {len(graded)}곳은 {counts}이에요. 참고용이며 순위나 추천이 아니에요."
