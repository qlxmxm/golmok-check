"""'같은 이름의 가게 수' 변수를 넣었을 때 성능이 오르는지 비교한다. 서비스 모델은 바꾸지 않는다.

사용: python pipeline/clean.py 뒤에 python pipeline/experiment_franchise.py
"""
import csv

import pandas as pd
from sklearn.metrics import roc_auc_score

from clean import DENSITY_SETS, HERE, OUT, load_dataset
from franchise import same_name_counts
from model_common import CATS, features
from train import EXCLUDE, LOCATION, fit_lgbm


def stores_with_names():
    with (HERE / "industries.csv").open(encoding="utf-8-sig", newline="") as f:
        ids = {i for r in csv.DictReader(f) for i in r["datasets"].split(";") if i}
    ids |= set(DENSITY_SETS)
    return pd.concat([load_dataset(i) for i in sorted(ids)], ignore_index=True).drop_duplicates("uid")


def main():
    df = pd.read_csv(OUT / "cohort.csv.gz", parse_dates=["open"])
    df = features(df[~df.industry.isin(EXCLUDE)].reset_index(drop=True))
    universe = stores_with_names()
    target = df[["uid", "open"]].merge(universe[["uid", "사업장명", "지번주소", "end"]], on="uid", how="left")
    df["same_name_n"] = same_name_counts(target, universe).to_numpy()

    train, valid, test = df[df.open_year <= 2020], df[df.open_year == 2021], df[df.open_year >= 2022]
    levels = {c: sorted(df[c].dropna().unique()) for c in CATS}
    print(f"같은 이름 3곳 이상인 가게: {(df.same_name_n >= 3).mean():.1%}")
    print(df.groupby(pd.cut(df.same_name_n, [-1, 0, 2, 9, 49, 10**9]), observed=True).label.agg(["size", "mean"]))
    for name, extra in (("지금", []), ("이름 수 추가", ["same_name_n"])):
        _, predict = fit_lgbm(train, valid, LOCATION + ["area"] + extra, levels)
        for split, part in (("검증", valid), ("시험", test)):
            print(f"{name} {split} AUC {roc_auc_score(part.label, predict(part)):.4f}")


if __name__ == "__main__":
    main()
