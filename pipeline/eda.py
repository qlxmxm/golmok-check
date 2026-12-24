"""1단계 탐색. 사용: python pipeline/eda.py → docs/eda_report.md (clean.py 실행 후)"""
import json
from pathlib import Path

import pandas as pd
from scipy.stats import rankdata

from clean import OUT

DOC = Path(__file__).resolve().parents[1] / "docs" / "eda_report.md"
FEATURES = {"area": "면적", "same_n_open": "주변 동일업종 수", "same_n_new_1y": "주변 동일업종 1년 개업",
            "same_n_closed_1y": "주변 동일업종 1년 폐업", "all_n_open": "주변 음식·미용 점포 수",
            "all_n_new_1y": "주변 1년 개업", "all_n_closed_1y": "주변 1년 폐업",
            "addr_prior_closed": "같은 주소의 과거 폐업 수", "open_year": "개업 연도"}


def auc(y, x):
    m = x.notna()
    y, r = y[m].to_numpy(), rankdata(x[m])
    pos = int(y.sum())
    neg = len(y) - pos
    return (r[y == 1].sum() - pos * (pos + 1) / 2) / (pos * neg) if pos and neg else float("nan")


def table(header, rows):
    return "\n".join(["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
                     + ["| " + " | ".join(map(str, r)) + " |" for r in rows])


def main():
    df = pd.read_csv(OUT / "cohort.csv.gz")
    stats = json.loads((OUT / "clean_stats.json").read_text(encoding="utf-8"))
    g = df.groupby("industry")
    rows = []
    for name, x in sorted(g, key=lambda t: -len(t[1])):
        k = int(x.label.sum())
        s = stats[name]
        verdict = "가능" if k >= 300 else "주의" if k >= 100 else "불가"
        if name == "노래방" and verdict == "가능":
            verdict = "주의"
        rows.append([name, f"{len(x):,}", f"{k:,}", f"{x.label.mean():.1%}",
                     f"{s['cancel_share_of_closed']:.0%}",
                     f"{s['drop_unknown_outcome'] / s['in_period']:.0%}",
                     f"{s['drop_no_coord'] / s['in_period']:.0%}", verdict])
    industry = table(["업종", "학습 행", "36개월 폐업", "폐업률", "폐업 중 말소", "결과 불명 제외", "좌표 없어 제외", "판정"], rows)

    years = df[df.open_year >= 2015].groupby("open_year").label.agg(["size", "mean"])
    by_year = table(["개업 연도", "행", "폐업률"], [[y, f"{int(r['size']):,}", f"{r['mean']:.1%}"] for y, r in years.iterrows()])

    feat = []
    for col, label in FEATURES.items():
        within = [(auc(x.label, x[col]), int(x.label.sum())) for _, x in g if x.label.sum() >= 300]
        within = [(a, w) for a, w in within if a == a]
        weighted = sum(a * w for a, w in within) / sum(w for _, w in within)
        q = g[col].rank(pct=True)
        if col == "addr_prior_closed":  # 0이 대부분이라 분위수 대신 0 / 1 이상으로 비교
            low, high = df.label[df[col] == 0].mean(), df.label[df[col] > 0].mean()
        else:
            low, high = df.label[q <= 0.2].mean(), df.label[q > 0.8].mean()
        feat.append([label, f"{weighted:.3f}", f"{min(a for a, _ in within):.3f}~{max(a for a, _ in within):.3f}",
                     f"{low:.1%}", f"{high:.1%}"])
    features = table(["변수", "AUC(업종 내, 가중)", "업종별 범위", "하위 20% 폐업률", "상위 20% 폐업률"], feat)

    gaps = []
    for name, x in g:
        m = x.area.isna().groupby(x.label).mean()
        share = x.area.isna().mean()
        if 0.001 < share < 0.999:  # 100%는 데이터셋에 면적 항목이 없는 것
            gaps.append([name, f"{share:.1%}", f"{m.get(1.0, 0):.1%}", f"{m.get(0.0, 0):.1%}"])
    gaps.sort(key=lambda r: -float(r[1][:-1]))
    area_gaps = table(["업종", "면적 결측", "폐업 쪽", "생존 쪽"], gaps[:12])
    gu = df.groupby("gu").label.agg(["size", "mean"])
    gu = gu[gu["size"] >= 1000].sort_values("mean")
    gu_line = f"{gu.index[0]} {gu['mean'].iloc[0]:.1%} ~ {gu.index[-1]} {gu['mean'].iloc[-1]:.1%}"

    DOC.write_text(f"""# 1단계 정제·탐색 보고

재현: `python pipeline/clean.py` → `python pipeline/eda.py`, 테스트 `python -m pytest pipeline`

학습 표본 **{len(df):,}행**, 36개월 내 폐업 **{df.label.mean():.1%}**. 개업 2015-01-01 ~ 2023-12-22 (노래방은 2010년부터).

## 정제 기준

- 폐업: `폐업`, 날짜가 있는 `취소·말소·직권폐업`. `영업정지`·`휴업`은 영업 중.
- 36개월 전 전출·제외, 날짜 없는 종료 상태는 학습에서 제외.
- 같은 지번주소+상호가 종료 ±30일 안에 다시 인허가되면 한 가게로 합침(추정 규칙).
- 식별자는 자치구 코드 + 관리번호.
- 좌표 없는 점포는 제외(주변 변수를 만들 수 없음).
- 백화점·마트·몰 주소의 점포는 제외(단기 행사 매장). 주변 점포 계산에서도 뺌.
- 변수는 개업일 전날까지의 정보. 반경 300m. 상호·업태·도로명주소는 변수로 쓰지 않음.

## 업종별

{industry}

## 개업 연도별

{by_year}

## 변수와 폐업의 관계

AUC 0.5는 관계 없음. 0.5보다 작으면 값이 클수록 폐업이 적음. 폐업 300건 이상 업종 기준.

{features}

- "같은 주소의 과거 폐업 수"의 두 열은 0회 / 1회 이상의 폐업률.
- 자치구별 폐업률(1,000행 이상): {gu_line}

## 면적 결측 (누수 점검, 면적 항목이 있는 업종 중 결측 많은 순)

{area_gaps}

## 해석과 위험

1. **위치 변수의 신호가 약함.** 주변 점포 변수의 업종 내 AUC가 0.50~0.53. 모델이 업종 평균 기준선을 크게 넘지 못할 수 있음.
2. **면적이 가장 강하지만 의심이 필요함.** 개업 당시 값이 아닐 수 있음. 제과점·육류판매·스포츠클럽·동물병원은 결측 자체가 폐업 여부와 달라 **누수**. 2단계에서 결측 여부가 드러나지 않게 처리하고, 면적을 넣은 모델과 뺀 모델을 비교.
3. **말소 날짜는 행정 처리일**이라 실제 폐업보다 늦을 수 있음(PC방 19%, 노래방 14%, 전자게임장 13%).
4. **결과 불명 제외가 큰 업종**(여행사, 의료기기)은 표본이 치우쳤을 수 있음.
5. **시기에 따라 폐업률이 달라짐.** 전체는 31~33%로 안정적이지만 업종별로는 다름(2015→2023 개업: 한식 30%→41%, 제과점 49%→62%, 미용실 27%→21%). 시간 순서 검증에서 보정이 어긋날 수 있음.
""", encoding="utf-8")
    print(DOC.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
