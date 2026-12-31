"""상권 업종별 '점포당 추정매출'을 넣으면 성능이 오르는지 비교한다. 서비스 모델은 바꾸지 않는다.

사용: python pipeline/clean.py 뒤에 python pipeline/experiment_sales.py
입력: data/raw/ 의 sales_area_2021~2023.zip (OA-15572), store_area_*.zip, trade_area.zip
개업한 분기의 '직전까지' 최근 4개 분기만 쓴다. 매출 자료가 2021년부터라 2021년 2분기 이후 개업만 비교한다.
"""
import io
import zipfile

import numpy as np
import pandas as pd
from pyproj import Transformer
from sklearn.metrics import roc_auc_score

from areas import RAW, read_areas, read_stats
from clean import OUT
from model_common import CATS, features
from train import EXCLUDE, LOCATION, fit_lgbm

NEAR = 300  # m. 경계 밖이면 이 거리 안의 가장 가까운 상권을 쓴다
EXTRA = ["sales_per_store", "sales_vs_city", "area_sales", "area_dist"]


def read_sales():
    frames = []
    for year in (2021, 2022, 2023):
        with zipfile.ZipFile(RAW / f"sales_area_{year}.zip") as z:
            df = pd.read_csv(io.BytesIO(z.read(z.namelist()[0])), encoding="cp949", usecols=range(8))
        df.columns = ["quarter", "type", "type_name", "code", "area_name", "industry_code", "industry", "sales"]
        frames.append(df[["quarter", "code", "industry_code", "sales"]])
    return pd.concat(frames, ignore_index=True)


def match_areas(xy):
    """점마다 (상권 코드, 거리). 안에 있으면 거리 0(겹치면 작은 상권), NEAR 밖이면 코드 -1."""
    code = np.full(len(xy), -1)
    dist = np.full(len(xy), np.inf)
    size = np.full(len(xy), np.inf)
    for area_code, _, _, _, rings in read_areas(RAW / "trade_area.zip"):
        pts = np.concatenate(rings)
        lo, hi = pts.min(axis=0), pts.max(axis=0)
        idx = np.flatnonzero(((xy >= lo - NEAR) & (xy <= hi + NEAR)).all(axis=1))
        if not len(idx):
            continue
        p = xy[idx]
        inside = np.zeros(len(idx), dtype=bool)
        d = np.full(len(idx), np.inf)
        for ring in rings:
            a, b = ring[:-1], ring[1:]
            v = b - a
            rel = p[:, None, :] - a[None, :, :]
            t = np.clip((rel * v).sum(-1) / np.maximum((v * v).sum(-1), 1e-9), 0, 1)
            d = np.minimum(d, np.linalg.norm(rel - t[..., None] * v, axis=-1).min(axis=1))
            crosses = (a[:, 1] > p[:, 1:2]) != (b[:, 1] > p[:, 1:2])
            x_at = a[:, 0] + (p[:, 1:2] - a[:, 1]) * v[:, 0] / np.where(v[:, 1] == 0, 1e-9, v[:, 1])
            inside ^= (crosses & (p[:, 0:1] < x_at)).sum(axis=1) % 2 == 1
        d[inside] = 0
        area = float((hi - lo).prod())
        better = (d <= NEAR) & ((d < dist[idx]) | ((d == dist[idx]) & (area < size[idx])))
        j = idx[better]
        code[j], dist[j], size[j] = area_code, d[better], area
    return code, np.where(code >= 0, dist, np.nan)


def sales_features(df, sales, stats):
    q = sales.merge(stats[["quarter", "code", "industry_code", "stores"]], on=["quarter", "code", "industry_code"])
    q = q[q.stores > 0]
    quarters = np.sort(q.quarter.unique())
    opened = df.open.dt.year * 10 + df.open.dt.quarter
    out = pd.DataFrame(np.nan, index=df.index, columns=EXTRA[:3])
    for quarter in np.sort(opened.unique()):
        past = q[q.quarter.isin(quarters[quarters < quarter][-4:])]
        if past.empty:
            continue
        rows = df.index[(opened == quarter) & (df.area_code >= 0)]
        cell = past.groupby(["code", "industry_code"])[["sales", "stores"]].sum()
        city = past.groupby("industry_code")[["sales", "stores"]].sum()
        total = past.groupby(["code", "quarter"]).sales.sum().groupby("code").mean()
        hit = cell.reindex(pd.MultiIndex.from_arrays([df.area_code[rows], df.code[rows]]))
        per = hit.sales.to_numpy() / hit.stores.to_numpy()
        base = city.sales / city.stores
        out.loc[rows, "sales_per_store"] = np.log1p(per)
        out.loc[rows, "sales_vs_city"] = per / base.reindex(df.code[rows]).to_numpy()
        out.loc[rows, "area_sales"] = np.log1p(total.reindex(df.area_code[rows]).to_numpy())
    return out


def within_industry_auc(part, p):
    scores = [(roc_auc_score(g.label, g.p), len(g))
              for _, g in part.assign(p=p).groupby("industry") if g.label.nunique() == 2 and len(g) >= 30]
    return np.average([s for s, _ in scores], weights=[n for _, n in scores])


def main():
    df = pd.read_csv(OUT / "cohort.csv.gz", parse_dates=["open"])
    df = features(df[~df.industry.isin(EXCLUDE) & (df.open >= "2021-04-01") & (df.open < "2024-01-01")]
                  .reset_index(drop=True))
    x, y = Transformer.from_crs("EPSG:4326", "EPSG:5181", always_xy=True).transform(
        df.lon.to_numpy(), df.lat.to_numpy())
    df["area_code"], df["area_dist"] = match_areas(np.column_stack([x, y]))
    stats = pd.concat([read_stats(p) for p in sorted(RAW.glob("store_area_*.zip"))], ignore_index=True)
    df[EXTRA[:3]] = sales_features(df, read_sales(), stats)

    year = df.open.dt.year
    train, valid, test = df[year == 2021], df[year == 2022], df[year == 2023]
    levels = {c: sorted(df[c].dropna().unique()) for c in CATS}
    print(f"학습 {len(train):,} / 검증 {len(valid):,} / 시험 {len(test):,}")
    print(f"상권에 연결 {(df.area_code >= 0).mean():.1%}, 업종 매출 값 있음 {df.sales_per_store.notna().mean():.1%}")
    preds = {}
    for name, extra in (("지금 변수", []), ("+ 추정매출", EXTRA)):
        _, predict = fit_lgbm(train, valid, LOCATION + ["area"] + extra, levels)
        for split, part in (("검증", valid), ("시험", test)):
            p = predict(part)
            print(f"{name} {split} AUC {roc_auc_score(part.label, p):.4f} 업종내 {within_industry_auc(part, p):.4f}")
        preds[name] = predict(test)

    rng, label, diff = np.random.default_rng(0), test.label.to_numpy(), []
    for _ in range(500):
        i = rng.integers(0, len(test), len(test))
        diff.append(roc_auc_score(label[i], preds["+ 추정매출"][i]) - roc_auc_score(label[i], preds["지금 변수"][i]))
    print("시험 AUC 차이 95%% 구간: %+.4f ~ %+.4f" % tuple(np.quantile(diff, [0.025, 0.975])))


if __name__ == "__main__":
    main()
