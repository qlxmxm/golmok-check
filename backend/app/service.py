"""단건 평가. 주변 점포 계산은 학습과 같은 pipeline 코드를 쓴다."""
import csv
import json
import re
import sys
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
from pyproj import Transformer
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))

from bundle import BUNDLE, RECORD, address_keys, closure_keys, key_hash, road_key  # noqa: E402
from clean import MALL, count_near  # noqa: E402
from model_common import as_category, calibrate, features, to_grade  # noqa: E402

MIN_SAMPLES = 30          # 반경 SAMPLE_RADIUS 안의 비슷한 점포가 이보다 적으면 "데이터 부족"
SAMPLE_RADIUS = 1000
MAX_GAP_TO_STORE = 500    # 가장 가까운 점포가 이보다 멀면 서울 점포 지역이 아니라고 보고 미식별
MIN_RECORDS = 30          # 이유의 과거 기록이 이보다 적으면 '사례가 적어요'
MIN_CONDITION = 10        # 이보다 적으면 비교하지 않는다
FULL = 0.2                # 막대가 끝까지 차는 차이 (3년 폐업)
AREA_SIMILAR = 0.02       # 상권의 1년 폐업은 차이의 폭이 작다
AREA_FULL = 0.1
CELL = 500                # 붐비는 정도를 견줄 '동네' 칸의 크기(m)
NEAR_ADDRESS = 50         # 이보다 먼 건물의 주소는 '근처 주소'로 보여 주지 않는다(m)
RADIUS = 300              # 주변 점포를 세는 반경(m). pipeline 의 count_near 와 같다
SIMILAR = 0.05            # 업종 전체와의 폐업 비율 차이가 이보다 작으면 "비슷"
DISCLAIMER = ("참고용 정보예요. 과거 점포의 폐업 이력을 바탕으로 하며 결과를 보장하지 않아요. "
              "'안정' 등급의 가게도 폐업할 수 있어요. 계약·투자 전에 현장 확인과 전문가 상담을 해 주세요.")


def split_by(names, bounds, array):
    return {str(n): array[a:b] for n, a, b in zip(names, bounds[:-1], bounds[1:])}


def compare(diff, base, similar, full, count):
    """기준과의 차이를 화면에 보일 말과 막대 정보로 바꾼다. diff 가 None 이면 비교하지 않는다."""
    if diff is None:
        return {"compare": "none", "label": "사례가 적어 비교하지 않아요"}
    kind = "similar" if abs(diff) < similar else "more" if diff > 0 else "less"
    much = "조금 " if kind == "similar" else ""
    label = f"{base}보다 {much}폐업이 {'많았어요' if diff > 0 else '적었어요'}"
    if count < MIN_RECORDS:
        label += " (사례가 적어요)"
    return {"compare": kind, "label": label, "diff": round(diff, 4), "full": full}


class Evaluator:
    areas = None  # 상권 통계(app.areas.Areas). 서버가 시작할 때 붙인다

    def __init__(self, bundle=BUNDLE, model_dir=ROOT / "models"):
        self.meta = json.loads((model_dir / "meta.json").read_text(encoding="utf-8"))
        self.booster = lgb.Booster(model_str=(model_dir / "lgbm.txt").read_text(encoding="utf-8"))
        with (ROOT / "pipeline" / "industries.csv").open(encoding="utf-8-sig", newline="") as f:
            self.industries = {r["name"]: r for r in csv.DictReader(f)}

        with np.load(bundle, allow_pickle=False) as z:
            data = {k: z[k] for k in z.files}
        self.as_of = pd.Timestamp(data["as_of"].item())
        self.to_meter = Transformer.from_crs("EPSG:4326", "EPSG:5174", always_xy=True)
        self.to_degree = Transformer.from_crs("EPSG:5174", "EPSG:4326", always_xy=True)

        # clean.count_near 가 받는 (트리, 개업일, 종료일, 폐업 여부) 형식
        parts = ("xy", "open", "end", "closed")
        self.density_index = (cKDTree(data["density_xy"]), *(data[f"density_{k}"] for k in parts[1:]))
        by_name = [split_by(data["store_names"], data["store_bounds"], data[f"store_{k}"]) for k in parts]
        self.industry_index = {n: (cKDTree(xy), *(d[n] for d in by_name[1:])) for n, xy in by_name[0].items()}
        self.samples = split_by(data["sample_names"], data["sample_bounds"], data["sample_xy"])
        columns = {c: split_by(data["sample_names"], data["sample_bounds"], data[f"record_{c}"]) for c in RECORD}
        self.records = {n: {c: columns[c][n] for c in RECORD} for n in self.samples}

        self.located = cKDTree(data["located_xy"])
        self.located_gu, self.gu_names = data["located_gu"], data["gu_names"]
        self.lots = data["lot_hash"], data["lot_xy"]
        self.dongs = data["dong_hash"], data["dong_xy"]
        self.near_tree, self.near_name = cKDTree(data["near_xy"]), data["near_name"]
        self.roads = data["road_hash"], data["road_xy"]
        self.closure_hash, self.closure_end = data["closure_hash"], data["closure_end"]
        self._sample_trees = {}
        self._crowd = {}
        self._cells = None
        self.heatmaps = {}  # 업종별 칸 등급 캐시 (데이터가 바뀌면 서버를 다시 켠다)

    def sample_tree(self, industry):
        if industry not in self._sample_trees:
            self._sample_trees[industry] = cKDTree(self.samples[industry])
        return self._sample_trees[industry]

    @staticmethod
    def find(book, key):
        hashes, xy = book
        if key is None:
            return None
        h = key_hash(key)
        i = int(np.searchsorted(hashes, h))
        return tuple(xy[i]) if i < len(hashes) and hashes[i] == h else None

    def prior_closures(self, address):
        """같은 지번주소에서 지금까지 폐업한 점포 수."""
        h = key_hash(closure_keys(pd.Series([address])).iat[0])
        lo, hi = np.searchsorted(self.closure_hash, h, "left"), np.searchsorted(self.closure_hash, h, "right")
        return int(np.searchsorted(self.closure_end[lo:hi], np.datetime64(self.as_of.date())))

    def locate(self, address=None, lat=None, lon=None):
        """(x, y, 구, 정확도, 맞춘 주소) 또는 (None, 이유)."""
        matched = None
        if lat is not None and lon is not None:
            x, y = self.to_meter.transform(lon, lat)
            accuracy = "좌표"
        else:
            lot, dong = address_keys(address)
            road = road_key(address)
            # 도로명주소 끝의 '(성수동1가)' 는 건물을 못 찾을 때 동 단위 위치로 쓴다
            if road and (m := re.search(r"(\S+구)\s.*\(([^(),\s]+(?:동|가))[,)]", address or "")):
                dong = f"{m[1]} {m[2]}"
            if point := self.find(self.lots, lot):
                (x, y), accuracy, matched = point, "지번", lot
            elif point := self.find(self.roads, road):
                (x, y), accuracy, matched = point, "도로명", road
            elif point := self.find(self.dongs, dong):
                (x, y), accuracy, matched = point, "동 단위", dong
            else:
                return None, "주소를 찾지 못했어요. '○○구 ○○동 123-4' 같은 지번주소, '○○구 ○○로 12' 같은 도로명주소, 또는 좌표를 입력해 주세요."
        distance, i = self.located.query((x, y))
        if distance > MAX_GAP_TO_STORE:
            return None, "서울의 점포 지역에서 벗어난 위치예요."
        code = self.located_gu[i]
        return (x, y, str(self.gu_names[code]) if code >= 0 else None, accuracy, matched), None

    def nearest_address(self, lat, lon):
        """누른 곳에서 가장 가까운 지번주소(인허가 기록이 있는 건물만). NEAR_ADDRESS m 안에 없으면 None."""
        distance, i = self.near_tree.query(self.to_meter.transform(lon, lat))
        if distance > NEAR_ADDRESS:
            return {"address": None, "distance_m": None}
        return {"address": self.near_name[i].decode("utf-8"), "distance_m": int(round(float(distance)))}

    def evaluate(self, industry, address=None, lat=None, lon=None, area=None):
        out = {"industry": industry, "grade": None, "reasons": [], "sample_count": None,
               "industry_trend": None, "industry_record": None, "nearby": None, "location": None, "notes": [],
               "data_as_of": self.as_of.date().isoformat(), "disclaimer": DISCLAIMER}
        found, problem = self.locate(address, lat, lon)
        if found is None:
            return {**out, "status": "unidentified", "notes": [problem]}
        x, y, gu, accuracy, matched = found
        lon2, lat2 = self.to_degree.transform(x, y)
        out["location"] = {"accuracy": accuracy, "lat": round(float(lat2), 6), "lon": round(float(lon2), 6), "gu": gu,
                           "address": matched}
        if accuracy == "동 단위":
            out["notes"].append("위치 정확도: 동 단위. 번지를 확인할 수 없어 동의 가운데 지점으로 계산했어요.")

        target = pd.DataFrame({"x": [x], "y": [y], "open": [self.as_of + pd.Timedelta(days=1)]})
        near_all = count_near(target, self.density_index).iloc[0]
        near_same = None
        if industry in self.industry_index:
            near_same = count_near(target, self.industry_index[industry]).iloc[0]
            out["nearby"] = {"radius_m": 300, "open": int(near_same.n_open),
                             "opened_1y": int(near_same.n_new_1y), "closed_1y": int(near_same.n_closed_1y)}
        if industry in self.records:
            # 화면에 함께 보이는 곳 수와 어긋나지 않도록 같은 기록으로 '폐업 경향'을 정한다
            label = self.records[industry]["label"]
            out["industry_record"] = {"count": int(len(label)), "closed": int(label.sum())}
            rate = float(label.mean())
            out["industry_trend"] = "낮음" if rate < 0.25 else "보통" if rate < 0.40 else "높음"

        if address and re.search(MALL, address):
            return {**out, "status": "mall",
                    "notes": out["notes"] + ["백화점·마트·몰 입점 점포는 단기 행사 매장이 섞여 있어 등급을 내지 않아요."]}
        if industry not in self.meta["graded_industries"]:
            why = ("이 업종은 점포 단위 등급을 낼 만큼 구분되지 않아요." if industry in self.industry_index
                   else "이 업종은 점포 인허가 기록이 없거나 분석 대상이 아니에요.")
            return {**out, "status": "stats_only", "notes": out["notes"] + [why]}

        xy = self.samples[industry]
        count = int((((xy[:, 0] - x) ** 2 + (xy[:, 1] - y) ** 2) <= SAMPLE_RADIUS ** 2).sum())
        out["sample_count"] = count
        if count < MIN_SAMPLES:
            return {**out, "status": "insufficient",
                    "notes": out["notes"] + [f"반경 1km 안의 비슷한 점포가 {count}곳뿐이라 등급을 내지 않아요."]}

        if area and industry not in self.meta["area_pool"]:
            out["notes"].append("이 업종은 면적 기록이 없어 면적은 반영하지 않았어요.")
            area = None
        # 번지를 확인한 주소만 '같은 주소' 이력을 쓴다 (동 단위 위치에서는 말하지 않는다)
        confirmed = bool(address) and accuracy == "지번"
        prior = self.prior_closures(address) if confirmed else 0
        out["prior_closed"] = prior if confirmed else None
        if accuracy == "도로명":
            out["notes"].append("도로명주소로는 같은 주소의 과거 폐업 이력을 확인하지 않았어요. 지번주소를 넣으면 함께 봐요.")
        p = self.predict(industry, gu, lat2, lon2, near_same, near_all, prior, area)
        if industry in self.meta["flat_industries"]:
            out["notes"].append("이 업종은 위치에 따른 차이를 구분하기 어려워요.")
        if prior:
            out["notes"].append(f"이 주소에서 과거에 폐업한 기록이 {prior}건 있어요.")
        out["reasons"] = self.reasons(industry, {**out["location"], "x": x, "y": y}, near_same)
        return {**out, "status": "graded", "grade": str(to_grade(np.array([p]))[0])}

    def predict(self, industry, gu, lat, lon, same, all_, prior, area):
        """보정 확률(화면에 내보내지 않음). 면적이 없으면 학습 분포로 평균낸다."""
        areas = [area] if area else self.meta["area_pool"].get(industry, [np.nan])
        row = {"industry": industry, "gu": gu, "lat": lat, "lon": lon, "open_month": self.as_of.month,
               "addr_prior_closed": prior}
        for prefix, near in (("same", same), ("all", all_)):
            row.update({f"{prefix}_{k}": int(near[k]) for k in ("n_open", "n_new_1y", "n_closed_1y")})
        # 면적 항목이 학습에 없던 업종은 결측으로 둔다
        if industry not in self.meta["area_pool"]:
            areas = [np.nan]
        frame = features(pd.DataFrame([row] * len(areas)).assign(area=areas))
        frame = as_category(frame, self.meta["levels"])[self.meta["features"]]
        raw = self.booster.predict(frame)
        return float(calibrate([industry] * len(areas), raw, self.meta["offsets"]).mean())

    def reasons(self, industry, where, same):
        """항상 같은 순서의 3가지: 1km 안의 과거 기록, 이 상권의 최근 1년, 300m 안의 같은 업종 수.

        첫째는 새로 문을 연 점포가 3년 안에 닫았는지(인허가), 둘째는 지금 있는 점포 전체의 최근 1년 폐업
        (서울시 상권분석)이다. 셋째는 폐업이 아니라 주변이 붐비는 정도다. 원인을 뜻하지 않는다.
        """
        return [self.near_record(industry, where), self.area_record(industry, where),
                self.crowd_record(industry, int(same.n_open))]

    def neighborhood_counts(self, industry):
        """서울의 동네(점포가 있던 CELL m 칸)마다 그 가운데 300m 안에 영업 중인 같은 업종 수."""
        if industry not in self._crowd:
            if self._cells is None:  # 모든 업종이 같은 칸을 쓴다
                self._cells = np.unique(np.floor(self.located.data / CELL), axis=0) * CELL + CELL / 2
            # count_near 의 n_open 과 같은 조건(기준일에 영업 중)만 남겨 한 번에 센다
            tree, opened, ended, _ = self.industry_index[industry]
            day = np.datetime64((self.as_of + pd.Timedelta(days=1)).date())
            now = (opened < day) & (np.isnat(ended) | (ended >= day))
            self._crowd[industry] = cKDTree(tree.data[now]).query_ball_point(self._cells, RADIUS, return_length=True)
        return self._crowd[industry]

    def crowd_record(self, industry, now):
        """서울의 동네들과 견준 붐비는 정도. 기준은 업종마다 다르다.

        '점포가 문을 연 자리'와 견주면 붐비는 곳끼리 비교하게 되어 쓰지 않는다.
        """
        values = self.neighborhood_counts(industry)
        low, high = np.quantile(values, [1 / 3, 2 / 3], method="lower")
        word = "적은 편" if now <= low else "많은 편" if now > high else "보통"
        return {"key": "open", "title": f"300m 안에 영업 중인 같은 업종 {now}곳",
                "text": f"서울의 다른 동네와 비교하면 {word}이에요.",
                "fill": round(float((values < now).mean()), 3), "compare": "none", "label": ""}

    def near_record(self, industry, where):
        data = self.records[industry]
        label = data["label"]
        total, total_closed = int(len(label)), int(label.sum())
        near = self.sample_tree(industry).query_ball_point([where["x"], where["y"]], SAMPLE_RADIUS)
        n, closed = len(near), int(label[near].sum())
        return {"key": "near", "title": f"1km 안의 {industry}",
                "text": f"이 좌표 1km에서 문을 연 {n:,}곳 중 {closed:,}곳이 3년 안에 폐업했어요.",
                "count": n, "closed": closed, "total_count": total, "total_closed": total_closed,
                **compare(closed / n - total_closed / total if n >= MIN_CONDITION else None,
                          "서울 업종 전체", SIMILAR, FULL, n)}

    def area_record(self, industry, where):
        item = {"key": "trade", "title": "이 상권의 최근 1년"}

        def plain(text, label=""):
            return {**item, "text": text, "compare": "none", "label": label}

        if self.areas is None:
            return plain("상권 통계를 불러오지 못했어요.")
        report = self.areas.report(where, industry)
        if "problem" in report:
            return plain(report["problem"])
        row = report["industry"]
        away = f"(경계에서 {report['distance_m']}m) " if report["distance_m"] else ""
        text = (f"{report['name']} 상권 {away}{industry} {row['stores']:,}곳, "
                f"최근 1년 폐업 {row['closed_1y']:,}곳 ({report['period']}까지)")
        if row["close_rate"] is None:
            return plain(text, "점포가 적어 비교하지 않아요")
        diff = (row["close_rate"] - row["seoul_close_rate"]) / 100
        return {**item, "text": text,
                **compare(diff, "서울 상권 평균", AREA_SIMILAR, AREA_FULL, row["stores"])}
