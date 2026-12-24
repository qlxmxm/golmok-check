"""상권 통계 묶음. 사용: python pipeline/areas.py (download.py 실행 후)

출력: models/areas.npz — 상권 경계(EPSG:5181)와 상권×업종×분기의 점포·개업·폐업 수.
출처: 서울 열린데이터광장 상권분석서비스 점포-상권(OA-15577), 영역-상권(OA-15560).
"""
import io
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import shapefile

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "models" / "areas.npz"
# 2025년 파일만 열 이름이 영문이라 순서로 맞춘다
COLUMNS = ["quarter", "type", "type_name", "code", "area_name", "industry_code", "industry",
           "plain", "stores", "open_rate", "opened", "close_rate", "closed", "franchise"]


def read_stats(path):
    with zipfile.ZipFile(path) as z:
        df = pd.read_csv(io.BytesIO(z.read(z.namelist()[0])), encoding="cp949")
    if len(df.columns) != len(COLUMNS):
        raise ValueError(f"{path.name}: 열 개수가 달라요 ({len(df.columns)})")
    df.columns = COLUMNS
    return df


def read_areas(path):
    """상권마다 (코드, 이름, 구, 유형, 링 목록). 링은 닫힌 좌표 배열이고 구멍도 링으로 둔다."""
    with zipfile.ZipFile(path) as z:
        files = {n.rsplit(".", 1)[1].lower(): io.BytesIO(z.read(n)) for n in z.namelist()}
    reader = shapefile.Reader(shp=files["shp"], dbf=files["dbf"], shx=files["shx"], encoding="utf-8")
    for item in reader.iterShapeRecords():
        rec, points = item.record, np.array(item.shape.points, dtype=np.float64)
        ends = [*item.shape.parts, len(points)]
        yield (int(rec["TRDAR_CD"]), rec["TRDAR_CD_N"], rec["SIGNGU_CD_"], rec["TRDAR_SE_1"],
               [points[a:b] for a, b in zip(ends, ends[1:])])


def build(area_zip, stat_zips):
    areas = sorted(read_areas(area_zip))
    codes, names, gus, types, rings = zip(*areas)
    stats = pd.concat([read_stats(p) for p in stat_zips], ignore_index=True)

    quarters = np.sort(stats.quarter.unique())
    industries = sorted(stats.industry.unique())
    index = (pd.Index(codes).get_indexer(stats.code), pd.Index(industries).get_indexer(stats.industry),
             np.searchsorted(quarters, stats.quarter))
    keep = index[0] >= 0  # 경계가 없는 상권은 위치와 연결할 수 없다
    shape = (len(codes), len(industries), len(quarters))
    out = {"names": np.array(names), "gus": np.array(gus), "types": np.array(types),
           "industries": np.array(industries), "quarters": quarters.astype(np.int32)}
    # 점포 수는 프랜차이즈를 포함한 '유사 업종 점포 수'. 원본의 개업·폐업률 분모와 같다.
    for key in ("stores", "opened", "closed"):
        cube = np.zeros(shape, dtype=np.int32)
        cube[tuple(i[keep] for i in index)] = stats[key].to_numpy()[keep]
        out[key] = cube

    flat = [ring for parts in rings for ring in parts]
    out["ring_xy"] = np.concatenate(flat)
    out["ring_bounds"] = np.cumsum([0] + [len(r) for r in flat])
    out["ring_area"] = np.repeat(np.arange(len(codes)), [len(parts) for parts in rings])
    return out


def main():
    OUT.parent.mkdir(exist_ok=True)
    np.savez_compressed(OUT, **build(RAW / "trade_area.zip", sorted(RAW.glob("store_area_*.zip"))))
    print(f"{OUT.name} {OUT.stat().st_size / 2**20:.1f}MB")


if __name__ == "__main__":
    main()
