"""마지막 성능 실험: 같은 주소의 '자리 이력' + LightGBM 설정 탐색 + CatBoost 앙상블. 서비스 모델은 바꾸지 않는다.

사용: pip install catboost 후, python pipeline/clean.py 뒤에 python pipeline/experiment_final.py
설정은 검증(2021년 개업)으로만 고르고, 시험(2022~2023년 개업)은 확인에만 쓴다.
"""
import itertools

import lightgbm as lgb
import numpy as np
import pandas as pd
from catboost import CatBoostClassifier
from sklearn.metrics import roc_auc_score

from clean import OUT, norm
from experiment_franchise import stores_with_names
from experiment_sales import within_industry_auc
from model_common import CATS, as_category, features
from train import EXCLUDE, LOCATION, fit_lgbm

HISTORY = ["hist_n", "hist_open_now", "hist_closed_n", "hist_short_share", "hist_mean_life",
           "hist_last_life", "hist_gap_days", "hist_same_n"]
DAY = np.timedelta64(1, "D")


def history(targets, universe):
    """같은 지번주소에서 대상 개업일 전에 있었던 가게들의 기록. 그날까지 알 수 있는 것만 쓴다."""
    u = universe.assign(addr=norm(universe["지번주소"]))
    u = u[u.addr.ne("") & u["open"].notna() & (u.status != "unknown")]
    by_addr = {a: (g["open"].to_numpy().astype("datetime64[D]"), g["end"].to_numpy().astype("datetime64[D]"),
                   (g.status == "closed").to_numpy(), g.industry.to_numpy()) for a, g in u.groupby("addr")}
    out = np.full((len(targets), len(HISTORY)), np.nan)
    for i, (addr, day, industry) in enumerate(zip(norm(targets["지번주소"]), targets["open"].to_numpy()
                                                  .astype("datetime64[D]"), targets.industry)):
        if addr not in by_addr:
            out[i, [0, 1, 2, 7]] = 0
            continue
        o, e, closed, ind = by_addr[addr]
        before = o < day
        ended = before & closed & (e < day)
        life = (e[ended] - o[ended]) / DAY
        row = [before.sum(), (before & (np.isnat(e) | (e >= day))).sum(), ended.sum(),
               np.nan, np.nan, np.nan, np.nan, (before & (ind == industry)).sum()]
        if len(life):
            last = np.argmax(e[ended])
            row[3:7] = [(life <= 1095).mean(), life.mean(), life[last], (day - e[ended][last]) / DAY]
        out[i] = row
    return pd.DataFrame(out, columns=HISTORY, index=targets.index)


def main():
    df = pd.read_csv(OUT / "cohort.csv.gz", parse_dates=["open"])
    df = features(df[~df.industry.isin(EXCLUDE)].reset_index(drop=True))
    universe = stores_with_names()
    known = pd.read_csv(OUT / "stores.csv.gz", usecols=["uid", "industry"]).drop_duplicates("uid")
    universe = universe.merge(known, on="uid", how="left")
    address = df[["uid"]].merge(universe[["uid", "지번주소"]], on="uid", how="left")
    df[HISTORY] = history(df[["open", "industry"]].assign(지번주소=address["지번주소"].to_numpy()), universe)

    train, valid, test = df[df.open_year <= 2020], df[df.open_year == 2021], df[df.open_year >= 2022]
    levels = {c: sorted(df[c].dropna().unique()) for c in CATS}
    base = LOCATION + ["area"]
    preds = {}

    def report(name, p_valid, p_test):
        preds[name] = p_test
        print(f"{name}: 검증 {roc_auc_score(valid.label, p_valid):.4f} / 시험 {roc_auc_score(test.label, p_test):.4f}"
              f" / 시험 업종내 {within_industry_auc(test, p_test):.4f}", flush=True)

    for name, cols in (("1 지금 변수", base), ("2 +자리 이력", base + HISTORY)):
        _, predict = fit_lgbm(train, valid, cols, levels)
        report(name, predict(valid), predict(test))

    cols = base + HISTORY
    lt, lv, ls = (as_category(d, levels)[cols + CATS] for d in (train, valid, test))
    best = None
    for leaves, child, rate, frac in itertools.product([31, 63, 127], [200, 500], [0.01, 0.03], [0.6, 0.9]):
        m = lgb.train({"objective": "binary", "num_leaves": leaves, "min_child_samples": child, "learning_rate": rate,
                       "feature_fraction": frac, "bagging_fraction": 0.8, "bagging_freq": 1, "lambda_l2": 5.0,
                       "metric": "auc", "verbose": -1, "seed": 0},
                      lgb.Dataset(lt, train.label), 4000, valid_sets=[lgb.Dataset(lv, valid.label)],
                      callbacks=[lgb.early_stopping(150, verbose=False)])
        score = m.best_score["valid_0"]["auc"]
        if best is None or score > best[0]:
            best = (score, m)
    lgb_valid, lgb_test = best[1].predict(lv), best[1].predict(ls)
    report("3 +설정 탐색", lgb_valid, lgb_test)

    ct, cv, cs = (d[cols + CATS].astype({c: object for c in CATS}).fillna({c: "" for c in CATS}) for d in (train, valid, test))
    cat = CatBoostClassifier(iterations=4000, learning_rate=0.03, depth=6, l2_leaf_reg=5, eval_metric="AUC",
                             cat_features=list(CATS), random_seed=0, verbose=False)
    cat.fit(ct, train.label, eval_set=(cv, valid.label), early_stopping_rounds=150)
    report("4 +CatBoost 앙상블", (lgb_valid + cat.predict_proba(cv)[:, 1]) / 2,
           (lgb_test + cat.predict_proba(cs)[:, 1]) / 2)

    rng, label, diff = np.random.default_rng(0), test.label.to_numpy(), []
    for _ in range(300):
        i = rng.integers(0, len(test), len(test))
        diff.append(roc_auc_score(label[i], preds["4 +CatBoost 앙상블"][i]) - roc_auc_score(label[i], preds["1 지금 변수"][i]))
    print("4-1 시험 AUC 차이 95%% 구간: %+.4f ~ %+.4f" % tuple(np.quantile(diff, [0.025, 0.975])))


if __name__ == "__main__":
    main()
