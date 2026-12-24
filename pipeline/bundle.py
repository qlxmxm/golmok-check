"""서비스용 데이터 묶음. 사용: python pipeline/bundle.py (clean.py 실행 후, 데이터가 바뀔 때마다)

출력: models/serving.npz
서버가 정제 데이터 전체(약 1GB 메모리) 대신 계산에 필요한 숫자 배열만 읽게 한다.
상호는 담지 않는다. 주소 검색·폐업 이력은 8바이트 해시로 담고, 지도에서 누른 곳의 '근처 주소'를
보여 주기 위한 지번주소(동·번지까지)만 글자로 담는다.
"""
import hashlib
import re
from pathlib import Path

import numpy as np
import pandas as pd

from clean import OUT, norm

BUNDLE = Path(__file__).resolve().parents[1] / "models" / "serving.npz"
RECORD = ["label", "open_year", "gu", "same_n_open", "same_n_closed_1y", "all_n_open", "addr_prior_closed", "area"]
ADDRESS = re.compile(r"(\S+구)\s+(\S+?(?:동|가|로))\s+(산?\d+(?:-\d+)?)")


def address_keys(address):
    """'서울특별시 성동구 행당동 4-6 ...' → ('성동구 행당동 4-6', '성동구 행당동')"""
    m = ADDRESS.search(address or "")
    if not m:
        d = re.search(r"(\S+구)\s+(\S+?(?:동|가))(?:\s|$)", address or "")
        return None, f"{d[1]} {d[2]}" if d else None
    gu, dong, number = m.groups()
    return f"{gu} {dong} {number.removesuffix('-0')}", f"{gu} {dong}"

# '왕십리로 115', '아차산로7길 12', '종로 1'. '을지로3가' 같은 동 이름은 번호 뒤 글자로 걸러진다.
ROAD = re.compile(r"(\S+구)\s+(\S+?(?:로|길))(?:\s*(\d+[가-힣]?길))?\s*(?:지하\s*)?(\d+(?:-\d+)?)(?![\d가-힣])")


def road_key(address):
    """'서울특별시 성동구 왕십리로 115, 1층 (성수동1가)' → '성동구 왕십리로 115'"""
    m = ROAD.search(address or "")
    if not m:
        return None
    gu, road, branch, number = m.groups()
    return f"{gu} {road}{branch or ''} {number.removesuffix('-0')}"


def closure_keys(addresses):
    """'같은 주소' 비교용. 사용자가 시 이름을 빼고 써도 맞도록 앞의 '서울특별시'를 뗀다."""
    return norm(addresses).str.replace(r"^서울(특별시|시)?", "", regex=True)


def key_hash(key):
    return int.from_bytes(hashlib.blake2b(key.encode(), digest_size=8).digest(), "little", signed=True)


def hashes(keys):
    return np.array([key_hash(k) for k in keys], dtype=np.int64)


def index_arrays(universe):
    """clean.index_stores 와 같은 조건(좌표와 결과를 아는 점포)의 배열."""
    u = universe[universe.x.notna() & universe.y.notna() & (universe.status != "unknown")]
    return {"xy": u[["x", "y"]].to_numpy(),
            "open": u["open"].to_numpy().astype("datetime64[D]"),
            "end": u["end"].to_numpy().astype("datetime64[D]"),
            "closed": (u["status"] == "closed").to_numpy()}


def book(located, key):
    """주소 키 → 대표 좌표(중앙값). 해시 순으로 정렬해 이진 탐색한다."""
    med = located[located[key].notna()].groupby(key)[["x", "y"]].median()
    h = hashes(med.index)
    order = np.argsort(h)
    return h[order], med.to_numpy()[order]


def build(data_dir=OUT):
    def read(name):
        df = pd.read_csv(data_dir / f"{name}.csv.gz", low_memory=False)
        return df.assign(open=pd.to_datetime(df.open), end=pd.to_datetime(df.end))

    stores, density = read("stores"), read("density")
    cohort = pd.read_csv(data_dir / "cohort.csv.gz", usecols=["industry", "x", "y", *RECORD])
    out = {"as_of": np.array(max(density.open.max(), stores.open.max()), dtype="datetime64[D]")}
    out.update({f"density_{k}": v for k, v in index_arrays(density).items()})

    # 업종별 배열은 이어 붙이고 경계만 기억한다
    names, parts = zip(*((n, index_arrays(g)) for n, g in stores.groupby("industry")))
    out["store_names"] = np.array(names)
    out["store_bounds"] = np.cumsum([0] + [len(p["xy"]) for p in parts])
    out.update({f"store_{k}": np.concatenate([p[k] for p in parts]) for k in parts[0]})

    names, parts = zip(*cohort.groupby("industry"))
    out["sample_names"] = np.array(names)
    out["sample_bounds"] = np.cumsum([0] + [len(p) for p in parts])
    out["sample_xy"] = np.concatenate([p[["x", "y"]].to_numpy() for p in parts])
    # 평가 이유에 쓰는 과거 기록. sample_xy 와 같은 순서
    for column in RECORD:
        values = np.concatenate([p[column].to_numpy() for p in parts])
        out[f"record_{column}"] = values.astype(str) if values.dtype == object else values

    located = density.dropna(subset=["x", "y", "지번주소"]).reset_index(drop=True)
    keys = [address_keys(a) for a in located["지번주소"]]
    located = located[["x", "y", "지번주소"]].assign(lot=[k[0] for k in keys], dong=[k[1] for k in keys])
    gu = located["지번주소"].str.extract(r"(\S+구)")[0].astype("category")
    out["located_xy"] = located[["x", "y"]].to_numpy()
    out["located_gu"] = gu.cat.codes.to_numpy().astype(np.int16)  # -1 = 구를 알 수 없음
    out["gu_names"] = np.array(gu.cat.categories.tolist())
    out["lot_hash"], out["lot_xy"] = book(located, "lot")
    lots = located[located.lot.notna()].groupby("lot")[["x", "y"]].median()
    out["near_xy"] = lots.to_numpy()
    out["near_name"] = np.char.encode(lots.index.to_numpy().astype(str), "utf-8")
    out["dong_hash"], out["dong_xy"] = book(located, "dong")
    roads = density.dropna(subset=["x", "y", "도로명주소"])
    roads = roads[["x", "y"]].assign(road=[road_key(a) for a in roads["도로명주소"]])
    out["road_hash"], out["road_xy"] = book(roads, "road")

    # 같은 주소의 과거 폐업 (학습과 같은 정의: 지번주소 전체가 같은 곳)
    both = pd.concat([density, stores]).drop_duplicates("uid")
    both = both[(both.status == "closed") & both.end.notna()]
    addr = closure_keys(both["지번주소"])
    h = hashes(addr[addr != ""])
    end = both.loc[addr != "", "end"].to_numpy().astype("datetime64[D]")
    order = np.lexsort((end, h))
    out["closure_hash"], out["closure_end"] = h[order], end[order]
    return out


def main():
    np.savez_compressed(BUNDLE, **build())
    print(f"{BUNDLE.name} {BUNDLE.stat().st_size / 2**20:.1f}MB")


if __name__ == "__main__":
    main()
