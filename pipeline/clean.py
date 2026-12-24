"""1단계 정제: 인허가 원본 → 학습 표본(cohort)과 점포 이력(stores).

사용: python pipeline/clean.py
출력: data/processed/cohort.csv.gz, stores.csv.gz, clean_stats.json

대형점포(백화점·마트·몰) 주소의 점포는 학습 대상과 주변 점포 계산에서 모두 뺀다.
누수 방지: 변수는 개업일 '이전'에 알 수 있던 것만 만든다.
"""
import csv
import json
from pathlib import Path

import numpy as np
import pandas as pd
from pyproj import Transformer
from scipy.spatial import cKDTree

from industry_coverage import ALIAS, HERE, SINCE, select
from profile_data import RAW, read_csv

OUT = RAW.parent / "processed"
HORIZON = 1096          # 36개월(일)
RADIUS = 300            # 주변 범위(m). 좌표는 EPSG:5174 (단위 m)
LAST_OPEN = "2023-12-22"  # 36개월 결과를 알 수 있는 마지막 개업일
FIRST_OPEN = "2015-01-01"
DENSITY_SETS = ["OA-16094", "OA-23059", "OA-16063"]  # 주변 '전체 점포' 기준


# 대형점포 입점 매장(단기 행사 매장이 많음). 주소는 개업 때 알 수 있어 누수가 아니다.
# '스마트'는 '마트'에서 제외. 일반 상가에 흔한 '플라자'는 'AK플라자'만.
MALL = r"백화점|(?<!스)마트|홈플러스|코스트코|아울렛|몰(?![가-힣])|쇼핑몰|스타필드|타임스퀘어|AK플라자|현대시티"


def is_mall(df):
    return (df["지번주소"].fillna("") + " " + df["도로명주소"].fillna("")).str.contains(MALL, regex=True)


def norm(s):
    return s.fillna("").str.replace(r"[\s\(\),\.\-·]", "", regex=True)


def add_outcome(df):
    """status: open(영업) / closed(폐업·말소) / moved(전출·제외) / unknown, end: 종료일."""
    state = df["영업상태명"].fillna("")
    detail = df["상세영업상태명"].fillna("")
    cancelled = state.str.contains("취소") & ~detail.str.contains("영업정지")
    closed = state.str.contains("폐업") & ~state.str.contains("제외") | cancelled
    moved = state.str.contains("제외")
    closed_on = pd.to_datetime(df["폐업일자"], errors="coerce")
    cancelled_on = pd.to_datetime(df["인허가취소일자"], errors="coerce")
    end = closed_on.fillna(cancelled_on).where(closed | moved)

    status = pd.Series("open", index=df.index)
    status[closed] = "closed"
    status[moved] = "moved"
    status[(closed | moved) & end.isna()] = "unknown"
    return df.assign(status=status, end=end, by_cancel=cancelled)


def add_uid(df):
    """관리번호는 일부 데이터셋에서 자치구끼리 겹치므로 자치구 코드를 붙여 식별한다."""
    return df.assign(uid=df["개방자치단체코드"] + ":" + df["관리번호"]).drop_duplicates("uid")


def load_dataset(inf_id, cache={}):
    if inf_id not in cache:
        df = read_csv(RAW / f"{ALIAS.get(inf_id, inf_id)}.csv").apply(lambda c: c.str.strip())
        cols = ["개방자치단체코드", "관리번호", "인허가일자", "인허가취소일자", "폐업일자", "영업상태명", "상세영업상태명",
                "업태구분명", "사업장명", "지번주소", "도로명주소", "좌표정보(X)", "좌표정보(Y)", "소재지면적"]
        df = add_uid(df.reindex(columns=cols))
        df = df[~is_mall(df)]
        df = add_outcome(df)
        df["open"] = pd.to_datetime(df["인허가일자"], errors="coerce")
        df["x"] = pd.to_numeric(df["좌표정보(X)"], errors="coerce")
        df["y"] = pd.to_numeric(df["좌표정보(Y)"], errors="coerce")
        cache[inf_id] = df[df["open"].notna()]
    return cache[inf_id]


def merge_chains(df):
    """같은 지번주소+상호가 종료 ±30일 안에 다시 인허가되면 한 가게로 합친다(재허가·승계 추정)."""
    df = df.assign(addr=norm(df["지번주소"]), nm=norm(df["사업장명"]))
    df = df.sort_values(["addr", "nm", "open"], kind="stable").reset_index(drop=True)
    same = (df.addr.ne("") & df.nm.ne("")
            & df.addr.eq(df.addr.shift()) & df.nm.eq(df.nm.shift()))
    keep = np.ones(len(df), dtype=bool)
    head = 0
    end, status = df["end"].to_numpy().copy(), df["status"].to_numpy().copy()
    opened = df["open"].to_numpy()
    month = np.timedelta64(30, "D")
    for i in np.flatnonzero(same.to_numpy()):
        if not same.iat[i - 1]:
            head = i - 1
        if pd.notna(end[head]) and abs(opened[i] - end[head]) <= month:
            end[head], status[head] = end[i], status[i]
            keep[i] = False
        else:
            head = i
    df["end"], df["status"] = end, status
    return df[keep]


def labels(df):
    """36개월 내 폐업=1, 생존=0, 알 수 없음=NaN(학습 제외)."""
    days = (df["end"] - df["open"]).dt.days
    early = days <= HORIZON
    y = pd.Series(0.0, index=df.index)
    y[(df["status"] == "closed") & early] = 1.0
    y[(df["status"] == "moved") & early] = np.nan
    y[df["status"] == "unknown"] = np.nan
    y[days < 0] = np.nan
    return y


def index_stores(universe):
    """좌표와 결과를 아는 점포로 검색 색인을 만든다."""
    u = universe[universe.x.notna() & universe.y.notna() & (universe.status != "unknown")]
    return (cKDTree(u[["x", "y"]].to_numpy()),
            u["open"].to_numpy().astype("datetime64[D]"),
            u["end"].to_numpy().astype("datetime64[D]"),
            (u["status"] == "closed").to_numpy())


def neighborhood(targets, universe, radius=RADIUS):
    """각 대상의 개업일 '전날까지' 정보로 주변 점포 수를 센다.

    n_open: 개업일에 영업 중이던 점포, n_new_1y: 직전 1년 개업, n_closed_1y: 직전 1년 폐업
    """
    return count_near(targets, index_stores(universe), radius)


def count_near(targets, index, radius=RADIUS):
    tree, u_open, u_end, u_closed = index
    day = np.timedelta64(1, "D")
    t_open = targets["open"].to_numpy().astype("datetime64[D]")
    near = tree.query_ball_point(targets[["x", "y"]].to_numpy(), radius)
    out = np.zeros((len(targets), 3), dtype=np.int32)
    for i, idx in enumerate(near):
        d = t_open[i]
        idx = np.asarray(idx, dtype=int)
        o, e = u_open[idx], u_end[idx]
        before = o < d
        recent_end = (e < d) & (e >= d - 365 * day)
        out[i] = (np.count_nonzero(before & (np.isnat(e) | (e >= d))),
                  np.count_nonzero(before & (o >= d - 365 * day)),
                  np.count_nonzero(before & recent_end & u_closed[idx]))
    return pd.DataFrame(out, columns=["n_open", "n_new_1y", "n_closed_1y"], index=targets.index)


def prior_closures_at_address(targets, universe):
    """같은 지번주소에서 개업일 이전에 폐업한 점포 수."""
    u = universe[(universe.status == "closed") & universe.end.notna()]
    ends = {a: np.sort(g.to_numpy()) for a, g in u.groupby(norm(u["지번주소"]))["end"] if a}
    addr = norm(targets["지번주소"])
    return pd.Series([int(np.searchsorted(ends[a], d)) if a in ends else 0
                      for a, d in zip(addr, targets["open"].to_numpy())], index=targets.index)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with (HERE / "industry_coverage.csv").open(encoding="utf-8-sig", newline="") as f:
        wanted = {r["name"]: r for r in csv.DictReader(f) if r["verdict"] in ("가능", "주의")}
    with (HERE / "industries.csv").open(encoding="utf-8-sig", newline="") as f:
        datasets = {r["name"]: r["datasets"].split(";") for r in csv.DictReader(f)}

    density = pd.concat([load_dataset(i) for i in DENSITY_SETS], ignore_index=True)
    stats, cohorts, stores = {}, [], []
    for name, info in wanted.items():
        parts = [select(load_dataset(i), name, i) for i in datasets[name]]
        df = merge_chains(pd.concat(parts, ignore_index=True))
        stores.append(df.assign(industry=name, code=info["code"]))

        target = df[df["open"].between(SINCE.get(name, FIRST_OPEN), LAST_OPEN)].copy()
        target["label"] = labels(target)
        s = {"records": len(df), "in_period": len(target),
             "drop_unknown_outcome": int(target.label.isna().sum()),
             "drop_no_coord": int((target.label.notna() & (target.x.isna() | target.y.isna())).sum())}
        target = target[target.label.notna() & target.x.notna() & target.y.notna()].copy()

        same = neighborhood(target, df).add_prefix("same_")
        all_ = neighborhood(target, density).add_prefix("all_")
        target = target.join(same).join(all_)
        target["addr_prior_closed"] = prior_closures_at_address(target, pd.concat([density, df]).drop_duplicates("uid"))
        cohorts.append(target.assign(industry=name, code=info["code"]))
        s.update(rows=len(target), closed_rate=round(float(target.label.mean()), 4))
        s["cancel_share_of_closed"] = round(float(target.loc[target.label == 1, "by_cancel"].mean()), 4)
        stats[name] = s
        print(name, s, flush=True)

    cohort = pd.concat(cohorts, ignore_index=True)
    tf = Transformer.from_crs("EPSG:5174", "EPSG:4326", always_xy=True)
    cohort["lon"], cohort["lat"] = tf.transform(cohort.x.to_numpy(), cohort.y.to_numpy())
    parts = cohort["지번주소"].fillna("").str.split()
    cohort["gu"], cohort["dong"] = parts.str[1], parts.str[2]
    cohort["area"] = pd.to_numeric(cohort["소재지면적"], errors="coerce").where(lambda a: a > 0)
    cohort["open_year"], cohort["open_month"] = cohort.open.dt.year, cohort.open.dt.month
    # 상호·주소 원문·종료일은 학습 표본에 남기지 않는다 (누수·불필요)
    keep = ["code", "industry", "uid", "open", "open_year", "open_month", "gu", "dong", "lat", "lon",
            "x", "y", "area", "same_n_open", "same_n_new_1y", "same_n_closed_1y",
            "all_n_open", "all_n_new_1y", "all_n_closed_1y", "addr_prior_closed", "label"]
    cohort[keep].to_csv(OUT / "cohort.csv.gz", index=False)
    pd.concat(stores, ignore_index=True)[["code", "industry", "uid", "open", "end", "status", "x", "y", "지번주소"]] \
        .to_csv(OUT / "stores.csv.gz", index=False)
    density[["uid", "open", "end", "status", "x", "y", "지번주소", "도로명주소"]].to_csv(OUT / "density.csv.gz", index=False)
    (OUT / "clean_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"cohort {len(cohort):,}행, 36개월 내 폐업 {cohort.label.mean():.1%}")


if __name__ == "__main__":
    main()
