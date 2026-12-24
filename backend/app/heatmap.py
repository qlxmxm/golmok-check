"""업종별 칸 등급. 칸 가운데 지점을 좌표로 한 곳 평가한 것과 같은 값을 한꺼번에 계산한다."""
import numpy as np
import pandas as pd

# service 를 먼저 불러야 pipeline 코드의 경로가 잡힌다
from .service import MAX_GAP_TO_STORE, MIN_SAMPLES, SAMPLE_RADIUS

from clean import count_near  # noqa: E402
from model_common import as_category, calibrate, features, to_grade  # noqa: E402

STEP_LAT, STEP_LON = 0.0045, 0.0057          # 약 500m
SOUTH, NORTH, WEST, EAST = 37.42, 37.71, 126.76, 127.19  # 서울을 덮는 범위


def heatmap(ev, industry):
    """[[위도, 경도, 등급], …]. 점포 지역이 아니거나 표본이 부족한 칸은 뺀다. 확률은 내보내지 않는다."""
    lat, lon = (a.ravel() for a in np.meshgrid(np.arange(SOUTH, NORTH, STEP_LAT),
                                               np.arange(WEST, EAST, STEP_LON), indexing="ij"))
    x, y = ev.to_meter.transform(lon, lat)
    xy = np.column_stack([x, y])
    distance, nearest = ev.located.query(xy)
    counts = ev.sample_tree(industry).query_ball_point(xy, SAMPLE_RADIUS, return_length=True)
    keep = (distance <= MAX_GAP_TO_STORE) & (counts >= MIN_SAMPLES)
    if not keep.any():
        return []
    lat, lon, x, y, nearest = lat[keep], lon[keep], x[keep], y[keep], nearest[keep]

    targets = pd.DataFrame({"x": x, "y": y, "open": ev.as_of + pd.Timedelta(days=1)})
    codes = ev.located_gu[nearest]
    rows = pd.DataFrame({"industry": industry,
                         "gu": [str(ev.gu_names[c]) if c >= 0 else None for c in codes],
                         "lat": lat, "lon": lon, "open_month": ev.as_of.month, "addr_prior_closed": 0})
    for prefix, index in (("same", ev.industry_index[industry]), ("all", ev.density_index)):
        rows = rows.join(count_near(targets, index).add_prefix(f"{prefix}_"))

    # 면적 입력이 없는 한 곳 평가와 똑같이, 학습 분포의 면적으로 평균낸다
    areas = ev.meta["area_pool"].get(industry, [np.nan])
    frame = features(rows.loc[rows.index.repeat(len(areas))].assign(area=np.tile(areas, len(rows))))
    frame = as_category(frame, ev.meta["levels"])[ev.meta["features"]]
    p = calibrate([industry] * len(frame), ev.booster.predict(frame), ev.meta["offsets"])
    grades = to_grade(p.reshape(len(rows), len(areas)).mean(axis=1))
    return [[round(float(a), 6), round(float(b), 6), str(g)] for a, b, g in zip(lat, lon, grades)]
