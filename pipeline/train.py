"""2단계 모델. 사용: python pipeline/train.py (clean.py 실행 후)

출력: models/ (모델, 등급 경계), docs/model_report.md
시간 분할: 학습 ~2020 개업 / 검증 2021 / 시험 2022~2023. 설정·업종 선정은 검증에서만 한다.
"""
import json
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from clean import OUT
from model_common import CATS, CUTS, GRADES, as_category, calibrate, features, shift, to_grade

ROOT = Path(__file__).resolve().parents[1]
MODELS, DOC = ROOT / "models", ROOT / "docs" / "model_report.md"
EXCLUDE = {"동물병원"}  # 1단계에서 '불가'
# 개업 연도는 넣지 않는다: 미래 연도는 학습에 없어 외삽이 된다.
LOCATION = ["lat", "lon", "open_month", "same_n_open", "same_n_new_1y", "same_n_closed_1y",
            "all_n_open", "all_n_new_1y", "all_n_closed_1y", "addr_prior_closed",
            "same_closed_ratio", "all_closed_ratio"]
MIN_AUC = 0.55      # 등급 제공 기준: 검증·시험 업종내 AUC
MAX_GAP = 0.05      # 등급 제공 기준: 시험에서 |평균 예측 - 실제 폐업률|
MIN_GROUP = 30      # 등급 순서를 확인할 때 쓰는 최소 점포 수


def split(df):
    year = df.open_year
    return df[year <= 2020], df[year == 2021], df[year >= 2022]


def hide_area_missing(df, train, seed=0):
    """면적 결측 여부가 폐업의 단서가 되지 않도록, 학습 구간의 같은 업종 값에서 뽑아 채운다.
    면적 항목이 없는 업종(학습 구간 값이 없음)은 결측으로 둔다."""
    rng = np.random.default_rng(seed)
    area = df.area.copy()
    for name, idx in df.groupby("industry").groups.items():
        pool = train.loc[train.industry == name, "area"].dropna().to_numpy()
        hole = idx[area.loc[idx].isna()]
        if len(pool) >= 30 and len(hole):
            area.loc[hole] = rng.choice(pool, len(hole))
        elif len(pool) < 30:
            area.loc[idx] = np.nan
    return df.assign(area=area)


def fit_offsets(industry, p, y):
    """업종별로 평균 예측이 실제 폐업률과 같아지는 로짓 이동값(절편 보정)."""
    offsets = {}
    for name in np.unique(industry):
        m = np.asarray(industry == name)
        lo, hi = -5.0, 5.0
        for _ in range(50):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if shift(p[m], mid).mean() < y[m].mean() else (lo, mid)
        offsets[str(name)] = float((lo + hi) / 2)
    return offsets


def scores(y, p):
    return roc_auc_score(y, p), average_precision_score(y, p), brier_score_loss(y, p)


def within_auc(df, p):
    s = pd.Series(p, index=df.index)
    return {n: roc_auc_score(x.label, s[x.index]) for n, x in df.groupby("industry") if x.label.nunique() == 2}


def weighted(aucs, df):
    w = df.groupby("industry").label.sum()
    return sum(a * w[n] for n, a in aucs.items()) / sum(w[n] for n in aucs)


def fit_baseline(train):
    rate = train.groupby("industry").label.mean()
    return lambda d: d.industry.map(rate).to_numpy()


def fit_logistic(train, cols):
    model = make_pipeline(ColumnTransformer([
        ("num", make_pipeline(SimpleImputer(strategy="median"), StandardScaler()), cols),
        ("cat", OneHotEncoder(handle_unknown="ignore"), CATS)]), LogisticRegression(max_iter=2000))
    model.fit(train[cols + CATS], train.label)
    return lambda d: model.predict_proba(d[cols + CATS])[:, 1]


def fit_lgbm(train, valid, cols, levels):
    best = None
    for leaves, min_child in [(15, 200), (31, 200), (63, 500)]:
        m = lgb.train(
            {"objective": "binary", "metric": "binary_logloss", "learning_rate": 0.02, "num_leaves": leaves,
             "min_data_in_leaf": min_child, "feature_fraction": 0.8, "bagging_fraction": 0.8,
             "bagging_freq": 1, "lambda_l2": 5.0, "seed": 0, "verbosity": -1},
            lgb.Dataset(as_category(train, levels)[cols + CATS], train.label), 3000,
            valid_sets=[lgb.Dataset(as_category(valid, levels)[cols + CATS], valid.label)],
            callbacks=[lgb.early_stopping(100, verbose=False)])
        loss = m.best_score["valid_0"]["binary_logloss"]
        if best is None or loss < best[0]:
            best = (loss, m)
    model = best[1]
    return model, lambda d: model.predict(as_category(d, levels)[cols + CATS])


def table(header, rows):
    return "\n".join(["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
                     + ["| " + " | ".join(map(str, r)) + " |" for r in rows])


def main():
    MODELS.mkdir(exist_ok=True)
    raw = pd.read_csv(OUT / "cohort.csv.gz")
    raw = features(raw[~raw.industry.isin(EXCLUDE)].reset_index(drop=True))
    df = hide_area_missing(raw, split(raw)[0])
    train, valid, test = split(df)
    levels = {c: sorted(df[c].dropna().unique()) for c in CATS}

    predictors = {"업종 평균(기준선)": fit_baseline(train)}
    boosters = {}
    for tag, cols in (("면적 제외", LOCATION), ("면적 포함", LOCATION + ["area"])):
        predictors[f"로지스틱, {tag}"] = fit_logistic(train, cols)
        boosters[tag], predictors[f"LightGBM, {tag}"] = fit_lgbm(train, valid, cols, levels)

    compare, preds = [], {}
    for name, predict in predictors.items():
        row = [name]
        for part in (valid, test):
            p = predict(part)
            auc, ap, brier = scores(part.label, p)
            row += [f"{auc:.3f}", f"{ap:.3f}", f"{brier:.4f}", f"{weighted(within_auc(part, p), part):.3f}"]
        compare.append(row)
        preds[name] = predict(test)

    chosen = "LightGBM, 면적 포함"
    predict, plain = predictors[chosen], predictors["LightGBM, 면적 제외"]

    rng = np.random.default_rng(0)
    y, a, b = test.label.to_numpy(), preds[chosen], preds["업종 평균(기준선)"]
    diff = [roc_auc_score(y[i], a[i]) - roc_auc_score(y[i], b[i])
            for i in (rng.integers(0, len(y), len(y)) for _ in range(200))]
    lo, hi = np.percentile(diff, [2.5, 97.5])

    # 업종별 보정은 검증 구간(2021)으로 맞추고, 시험 구간에서 확인
    offsets = fit_offsets(valid.industry.to_numpy(), predict(valid), valid.label.to_numpy())
    va, ta = within_auc(valid, predict(valid)), within_auc(test, predict(test))
    raw_p = predict(test)
    cal_p = calibrate(test.industry, raw_p, offsets)
    graded = test.assign(p=cal_p, raw=raw_p, grade=to_grade(cal_p))
    rates = graded.pivot_table(index="industry", columns="grade", values="label", aggfunc="mean")
    counts = pd.crosstab(graded.industry, graded.grade)
    offered, flat, industry_rows = [], [], []
    for name in sorted(va, key=lambda n: -va[n]):
        g = graded[graded.industry == name]
        r = rates.loc[name].reindex(GRADES)
        n = counts.loc[name].reindex(GRADES, fill_value=0)
        ordered = r[n >= MIN_GROUP].dropna().is_monotonic_increasing
        gap = g.p.mean() - g.label.mean()
        reasons = [t for t, bad in (("구분력", va[name] < MIN_AUC or ta[name] < MIN_AUC),
                                    ("보정", abs(gap) > MAX_GAP), ("순서", not ordered)) if bad]
        if not reasons:
            offered.append(name)
        if n.max() / len(g) >= 0.95:  # 거의 한 등급뿐: 위치에 따른 차이를 구분하기 어려움
            flat.append(name)
        cells = [f"{r[x]:.0%} ({n[x]:,})" if n[x] else "-" for x in GRADES]
        industry_rows.append([name, f"{len(g):,}", f"{va[name]:.3f}", f"{ta[name]:.3f}",
                              f"{g.raw.mean() - g.label.mean():+.1%}", f"{gap:+.1%}", *cells,
                              "등급" if not reasons else "상권 통계 (" + "·".join(reasons) + ")"])

    by_grade = graded.groupby("grade").label.agg(["size", "mean"]).reindex(GRADES)
    p = cal_p
    bins = pd.qcut(p, 10, labels=False, duplicates="drop")
    calib = [[int(i) + 1, f"{p[bins == i].mean():.1%}", f"{test.label.to_numpy()[bins == i].mean():.1%}"]
             for i in np.unique(bins)]

    model = boosters["면적 포함"]
    cols = LOCATION + ["area"] + CATS
    contrib = model.predict(as_category(test, levels)[cols], pred_contrib=True)[:, :-1]
    importance = sorted(zip(cols, np.abs(contrib).mean(axis=0)), key=lambda t: -t[1])

    # LightGBM 은 한글 경로에 직접 저장하지 못해 문자열로 받아 쓴다
    (MODELS / "lgbm.txt").write_text(model.model_to_string(num_iteration=model.best_iteration), encoding="utf-8")
    (MODELS / "meta.json").write_text(json.dumps(
        {"features": cols, "levels": levels, "grade_cuts": CUTS, "offsets": offsets,
         "graded_industries": offered, "flat_industries": flat,
         # 서비스에서 면적 입력이 없을 때 평균낼 값(업종별 학습 구간 분위수), 업종 자체의 폐업률(검증 구간)
         "area_pool": {n: [float(v) for v in x.area.quantile(np.linspace(0.05, 0.95, 19))]
                       for n, x in train.groupby("industry") if x.area.notna().sum() >= 30},
         "base_rate": {n: float(v) for n, v in valid.groupby("industry").label.mean().items()}},
        ensure_ascii=False, indent=1), encoding="utf-8")

    head = ["모델"] + [f"{s} {m}" for s in ("검증", "시험") for m in ("AUC", "PR-AUC", "Brier", "업종내 AUC")]
    DOC.write_text(f"""# 2단계 모델 보고

재현: `python pipeline/clean.py` → `python pipeline/train.py` → `python pipeline/bundle.py`

학습 {len(train):,} (~2020 개업) / 검증 {len(valid):,} (2021) / 시험 {len(test):,} (2022~2023).
시험 폐업률 {test.label.mean():.1%}, 학습 {train.label.mean():.1%}.

## 모델 비교

{table(head, compare)}

- **업종내 AUC**: 같은 업종 안에서 순위를 맞히는 정도(0.5 = 무작위). 등급의 쓸모는 이 값이 좌우함.
- 선택 모델({chosen})과 기준선의 시험 AUC 차이 95% 구간: {lo:+.3f} ~ {hi:+.3f}

## 등급별 실제 폐업률 (시험, 업종별 보정 후)

절대 기준: 보정 확률 25% 미만 안정, 25~40% 보통, 40% 이상 주의. 업종이 달라도 같은 뜻.

{table(["등급", "점포", "36개월 내 폐업"], [[g, f"{int(r['size']):,}", f"{r['mean']:.1%}"] for g, r in by_grade.iterrows()])}

## 업종별

제공 기준: 검증·시험 업종내 AUC {MIN_AUC} 이상, 보정 오차 {MAX_GAP:.0%} 이내, {MIN_GROUP}곳 이상인 등급끼리 안정<보통<주의.
등급 칸은 실제 폐업률(점포 수).

{table(["업종", "시험 점포", "검증 AUC", "시험 AUC", "보정 전 오차", "보정 후 오차", "안정", "보통", "주의", "제공"], industry_rows)}

등급 제공 **{len(offered)}개 업종**: {", ".join(offered)}

## 보정 (시험, 예측 구간 10개)

{table(["구간", "평균 예측", "실제"], calib)}

## 요인 중요도 (SHAP 절대값 평균, 시험)

{table(["변수", "평균 |SHAP|"], [[n, f"{v:.3f}"] for n, v in importance])}

## 한계

- 보정은 2021년 개업분 기준. 이후 폐업 경향이 바뀌면 어긋남. 서비스에서는 36개월 결과가 나온 가장 최근 개업분으로 다시 보정해야 함.
- 학습 구간의 마지막 개업분(2020)의 36개월 결과는 2023년에야 알 수 있음. 2022~2023년 시험은 개업일 순 분할이며, 당시에 실제로 학습 가능했던 모델과는 다름.
- 25/40 경계와 제공 기준은 시험 결과를 본 뒤 정함. 시험 구간 결과를 보고 등급 제공 업종을 걸렀으므로, 그 업종들의 시험 성능은 다소 낙관적일 수 있음.
- 면적은 개업 당시 값이 아닐 수 있음. 결측은 같은 업종 학습 값에서 뽑아 채움.
- 백화점·마트·몰 주소의 점포는 단기 행사 매장이 많아 제외함. 그런 곳에는 등급을 제공하지 않음. 주소 키워드로 걸러 빠뜨리거나 잘못 뺀 곳이 있을 수 있음.
- 한의원의 높은 AUC와 노래방의 0.5 미만 AUC는 원인 미확인.
""", encoding="utf-8")
    print(DOC.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
