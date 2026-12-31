"""인허가 자료의 '세부 업태'와 주소의 '층'을 넣으면 성능이 오르는지 비교한다. 서비스 모델은 바꾸지 않는다.

사용: python pipeline/clean.py 뒤에 python pipeline/experiment_shop.py
"""
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from clean import OUT
from experiment_franchise import stores_with_names
from experiment_sales import within_industry_auc
from model_common import CATS, features
from train import EXCLUDE, LOCATION, fit_lgbm


def floor_of(address):
    """주소 글자에서 층. 지하는 음수, 적혀 있지 않으면 NaN."""
    text = address.fillna("")
    basement = text.str.extract(r"(?:지하|\bB)\s*(\d{0,2})\s*층")[0]
    ground = pd.to_numeric(text.str.extract(r"(?<![\d.])(\d{1,2})\s*층")[0], errors="coerce")
    below = -pd.to_numeric(basement.replace("", "1"), errors="coerce")
    return below.fillna(ground)


def main():
    df = pd.read_csv(OUT / "cohort.csv.gz", parse_dates=["open"])
    df = features(df[~df.industry.isin(EXCLUDE)].reset_index(drop=True))
    raw = stores_with_names()[["uid", "업태구분명", "지번주소", "도로명주소"]]
    raw = df[["uid"]].merge(raw, on="uid", how="left")
    df["subtype"] = raw["업태구분명"].replace("", np.nan).to_numpy()
    df["floor"] = floor_of(raw["도로명주소"]).fillna(floor_of(raw["지번주소"])).to_numpy()

    print(f"업태 있음 {df.subtype.notna().mean():.1%} (종류 {df.subtype.nunique()}), 층 있음 {df.floor.notna().mean():.1%}")
    where = np.select([df.floor.isna(), df.floor < 0, df.floor == 1], ["모름", "지하", "1층"], "2층 이상")
    print(df.groupby(where).label.agg(["size", "mean"]))

    train, valid, test = df[df.open_year <= 2020], df[df.open_year == 2021], df[df.open_year >= 2022]
    preds = {}
    for name, extra, cats in (("지금 변수", [], []), ("+ 층", ["floor"], []),
                              ("+ 업태", [], ["subtype"]), ("+ 업태·층", ["floor"], ["subtype"])):
        base = ["industry", "gu"]
        CATS[:] = base + cats  # fit_lgbm 이 같은 목록을 본다
        levels = {c: sorted(df[c].dropna().unique()) for c in CATS}
        _, predict = fit_lgbm(train, valid, LOCATION + ["area"] + extra, levels)
        for split, part in (("검증", valid), ("시험", test)):
            p = predict(part)
            print(f"{name} {split} AUC {roc_auc_score(part.label, p):.4f} 업종내 {within_industry_auc(part, p):.4f}")
        preds[name] = predict(test)
        CATS[:] = base

    rng, label, diff = np.random.default_rng(0), test.label.to_numpy(), []
    for _ in range(300):
        i = rng.integers(0, len(test), len(test))
        diff.append(roc_auc_score(label[i], preds["+ 업태·층"][i]) - roc_auc_score(label[i], preds["지금 변수"][i]))
    print("업태·층 시험 AUC 차이 95%% 구간: %+.4f ~ %+.4f" % tuple(np.quantile(diff, [0.025, 0.975])))


if __name__ == "__main__":
    main()
