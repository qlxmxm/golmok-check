"""업종별 학습 표본을 세고 분석 가능 여부를 판정한다.

사용: python pipeline/industry_coverage.py → pipeline/industry_coverage.csv
표본: 2015-01-01 ~ 2023-12-22 인허가(36개월 결과를 알 수 있는 개업분).
폐업: 영업상태에 '폐업'이 있고 인허가 후 1096일 안에 폐업일자가 있는 것.
      '취소/말소', '제외/삭제/전출' 상태는 폐업으로 세지 않고 비율만 기록한다.
판정: 가능 = 폐업 300건 이상, 주의 = 100~299건, 불가 = 100건 미만이거나 폐업일자를 믿기 어려움.
"""
import csv
from pathlib import Path

import pandas as pd

from profile_data import RAW, read_csv

HERE = Path(__file__).parent
ALIAS = {"OA-16094": "general_restaurant", "OA-23059": "rest_restaurant", "OA-16063": "beauty"}
G, R = "OA-16094", "OA-23059"

# 업태 필터: 업종명 -> {데이터셋: 업태구분명 목록}. 없는 업종은 데이터셋 전체.
FILTERS = {
    "한식음식점": {G: ["한식", "식육(숯불구이)", "냉면집", "탕류(보신용)"]},
    "일식음식점": {G: ["일식", "횟집", "복어취급"]},
    "중식음식점": {G: ["중국식"]},
    "양식음식점": {G: ["경양식", "패밀리레스트랑"]},
    "분식전문점": {G: ["분식", "김밥(도시락)"]},
    "호프-간이주점": {G: ["호프/통닭", "정종/대포집/소주방", "감성주점"]},
    "커피-음료": {R: ["커피숍", "다방", "전통찻집"], G: ["까페"]},
    "패스트푸드점": {R: ["패스트푸드"], G: ["패스트푸드"]},
    "제과점": {"OA-16084": ["제과점영업"], R: ["과자점"]},
    "미용실": {"OA-16063": ["일반미용업"]},
    "네일숍": {"OA-16063": ["네일아트업"]},
    "피부관리실": {"OA-16063": ["피부미용업"]},
    "일반의원": {"OA-16480": ["의원"]},
    "치과의원": {"OA-16480": ["치과의원"]},
    "한의원": {"OA-16480": ["한의원"]},
    "육류판매": {"OA-16071": ["식육판매업"]},
    "주유소": {"OA-16110": ["주유소"]},
}
# 업태 대신 상호명으로 분류하는 업종
CHICKEN = r"치킨|통닭|닭강정|BBQ|비비큐|BHC|비에이치씨|교촌|굽네|네네|처갓집|페리카나|푸라닭|60계|호식이|또래오래|멕시카나"
# 'BBQ' 로만 걸린 고깃집·스테이크집 제외용
NOT_CHICKEN = r"바베큐|바비큐|스테이크|목살|고기|캠핑|플래터"
CHICKEN_TYPES = ["호프/통닭", "통닭(치킨)", "한식", "기타", "분식", "기타 휴게음식점", "일반조리판매"]
NAME_FILTERS = {"반찬가게": "반찬"}
# 개업 표본이 적어 기간을 넓히는 업종 (넓혀도 판정은 '주의'까지)
SINCE = {"노래방": "2010-01-01"}
# 건수와 무관하게 판정을 낮추는 업종 (이유)
OVERRIDE = {
    "여관": ("불가", "새로 여는 여관이 적어 표본 부족(2015~2023년 개업 47곳 중 36개월 내 폐업 4곳)"),
}


def is_chicken(df):
    names = df["사업장명"].fillna("")
    other = names.str.contains(CHICKEN.replace("|BBQ", ""), case=False)
    bbq_only = names.str.contains("BBQ", case=False) & ~other
    return (other | (bbq_only & ~names.str.contains(NOT_CHICKEN))) & df["업태구분명"].isin(CHICKEN_TYPES)


def select(df, industry, inf_id):
    """데이터셋에서 해당 업종의 행만 고른다."""
    if industry == "치킨전문점":
        return df[is_chicken(df)]
    if industry in NAME_FILTERS:
        df = df[df["사업장명"].fillna("").str.contains(NAME_FILTERS[industry])]
    elif inf_id in (G, R):  # 치킨으로 분류한 곳은 다른 외식 업종에서 제외 (중복 방지)
        df = df[~is_chicken(df)]
    if industry in FILTERS:
        df = df[df["업태구분명"].isin(FILTERS[industry].get(inf_id, []))]
    return df


def load(inf_id, cache={}):
    if inf_id not in cache:
        df = read_csv(RAW / f"{ALIAS.get(inf_id, inf_id)}.csv").apply(lambda c: c.str.strip())
        for col in ("인허가일자", "폐업일자"):
            raw = df[col] if col in df else pd.Series(None, index=df.index, dtype=object)
            df[col] = pd.to_datetime(raw, errors="coerce")
        keep = ["인허가일자", "폐업일자", "영업상태명", "업태구분명", "사업장명"]
        cache[inf_id] = df.reindex(columns=keep)
    return cache[inf_id]


def main():
    with (HERE / "industries.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    out = []
    for r in rows:
        base = {"code": r["code"], "name": r["name"], "group": r["group"]}
        if r["tier"] == "B":
            out.append({**base, "verdict": "상권통계", "reason": r["note"] or "점포 인허가 기록 없음"})
            continue
        parts = []
        for inf_id in r["datasets"].split(";"):
            df = load(inf_id)
            df = select(df, r["name"], inf_id)
            parts.append(df)
        df = pd.concat(parts)
        df = df[df["인허가일자"].between(SINCE.get(r["name"], "2015-01-01"), "2023-12-22")]
        closed = df["영업상태명"].fillna("").str.contains("폐업")
        fast = closed & ((df["폐업일자"] - df["인허가일자"]).dt.days <= 1096)
        other = df["영업상태명"].fillna("").str.contains("취소|제외")
        fill = df.loc[closed, "폐업일자"].notna().mean() if closed.any() else 0.0
        n, k = len(df), int(fast.sum())
        verdict = "가능" if k >= 300 and fill >= 0.9 else "주의" if k >= 100 and fill >= 0.7 else "불가"
        reason = "" if verdict == "가능" else f"폐업 표본 {k}건, 폐업일자 채움 {fill:.0%}"
        if r["name"] in SINCE:
            verdict = "주의" if verdict != "불가" else verdict
            reason = f"{SINCE[r['name']][:4]}년 개업분부터 사용. 폐업 표본 {k}건"
        verdict, reason = OVERRIDE.get(r["name"], (verdict, reason))
        out.append({**base, "verdict": verdict, "openings": n, "closed_36m": k,
                    "close_date_fill": f"{fill:.2f}",
                    "cancelled_share": f"{other.mean():.2f}" if n else "", "reason": reason})

    fields = ["code", "name", "group", "verdict", "openings", "closed_36m",
              "close_date_fill", "cancelled_share", "reason"]
    with (HERE / "industry_coverage.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fields)
        w.writeheader()
        w.writerows(out)

    for v in ("가능", "주의", "불가", "상권통계"):
        sub = [o for o in out if o["verdict"] == v]
        print(f"\n[{v}] {len(sub)}개")
        print(", ".join(o["name"] + (f"({o['openings']}/{o['closed_36m']}, 취소 {o['cancelled_share']})"
                                     if "openings" in o else "") for o in sub))


if __name__ == "__main__":
    main()
