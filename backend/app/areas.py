"""상권 통계. pipeline/areas.py 가 만든 models/areas.npz 만 읽는다. 등급이나 예측이 아닌 과거 집계다."""
import numpy as np
from pyproj import Transformer

NEAR = 50        # 경계 밖이어도 이 거리(m) 안이면 가장 가까운 상권으로 보고, 거리를 함께 알린다
MIN_STORES = 5   # 점포가 이보다 적으면 비율을 내지 않는다
NEED_LOT = "번지를 확인해야 어느 상권인지 알 수 있어요. 건물 번호까지 쓰거나 지도를 눌러 주세요."
OUTSIDE = "이 위치는 서울시가 정한 상권 영역 밖이라 상권 통계가 없어요."


def ring_hit(ring, p):
    """점이 링 안인지(교차 횟수의 홀짝)와 링까지의 거리."""
    a, b = ring[:-1], ring[1:]
    d = b - a
    cross = (a[:, 1] > p[1]) != (b[:, 1] > p[1])
    at = a[cross, 0] + (p[1] - a[cross, 1]) * d[cross, 0] / d[cross, 1]
    t = np.clip(((p - a) * d).sum(1) / np.maximum((d * d).sum(1), 1e-9), 0, 1)
    return int((p[0] < at).sum()) % 2, float(np.sqrt(((p - a - t[:, None] * d) ** 2).sum(1)).min())


class Areas:
    def __init__(self, path):
        with np.load(path, allow_pickle=False) as z:
            data = {k: z[k] for k in z.files}
        self.names, self.gus, self.types = data["names"], data["gus"], data["types"]
        self.industries = [str(n) for n in data["industries"]]
        self.quarters = data["quarters"]
        self.cube = {k: data[k] for k in ("stores", "opened", "closed")}
        bounds = data["ring_bounds"]
        self.rings = [data["ring_xy"][a:b] for a, b in zip(bounds[:-1], bounds[1:])]
        self.ring_area = data["ring_area"]
        self.low = np.array([r.min(0) for r in self.rings])
        self.high = np.array([r.max(0) for r in self.rings])
        self.to_meter = Transformer.from_crs("EPSG:4326", "EPSG:5181", always_xy=True)
        # 서울의 모든 상권을 합친 업종별 최근 1년 폐업률
        total = self.cube["stores"][:, :, -4:].sum(axis=0).mean(axis=1)
        closed = self.cube["closed"][:, :, -4:].sum(axis=(0, 2))
        self.seoul_rate = np.divide(closed * 100, total, out=np.zeros(len(total)), where=total > 0)

    def find(self, lat, lon):
        """(상권 번호, 경계까지 거리 m). 안에 있으면 거리 0, 근처에도 없으면 None."""
        p = np.array(self.to_meter.transform(lon, lat))
        near = np.where(((self.low - NEAR <= p) & (p <= self.high + NEAR)).all(axis=1))[0]
        parity, distance = {}, {}
        for i in near:
            odd, d = ring_hit(self.rings[i], p)
            area = int(self.ring_area[i])
            parity[area] = parity.get(area, 0) ^ odd  # 구멍 링은 안팎을 뒤집는다
            distance[area] = min(distance.get(area, np.inf), d)
        inside = [a for a, odd in parity.items() if odd]
        if inside:
            return min(inside, key=lambda a: distance[a]), 0
        if not distance:
            return None
        area = min(distance, key=distance.get)
        return (area, max(round(distance[area]), 1)) if distance[area] <= NEAR else None

    def row(self, area, j):
        stores, opened, closed = (self.cube[k][area, j, -4:] for k in ("stores", "opened", "closed"))
        now, average = int(stores[-1]), float(stores.mean())
        enough = now >= MIN_STORES and average > 0
        return {"industry": self.industries[j], "stores": now,
                "opened_1y": int(opened.sum()), "closed_1y": int(closed.sum()),
                "close_rate": round(float(closed.sum()) * 100 / average, 1) if enough else None,
                "seoul_close_rate": round(float(self.seoul_rate[j]), 1)}

    def history(self, area, j):
        """연도별 마지막 분기의 점포 수와 그해 개업·폐업 합."""
        out = []
        for year in sorted({int(q) // 10 for q in self.quarters}):
            at = np.where(self.quarters // 10 == year)[0]
            stores, opened, closed = (self.cube[k][area, j, at] for k in ("stores", "opened", "closed"))
            out.append({"year": year, "quarters": len(at), "stores": int(stores[-1]),
                        "opened": int(opened.sum()), "closed": int(closed.sum())})
        return out

    def report(self, location, industry=None):
        """location 은 평가 결과의 location. industry 를 주면 그 업종의 추이, 없으면 상권의 업종 목록."""
        if location["accuracy"] == "동 단위":
            return {"problem": NEED_LOT}
        found = self.find(location["lat"], location["lon"])
        if found is None:
            return {"problem": OUTSIDE}
        area, distance = found
        q = int(self.quarters[-1])
        out = {"name": str(self.names[area]), "type": str(self.types[area]), "gu": str(self.gus[area]),
               "distance_m": distance, "period": f"{q // 10}년 {q % 10}분기"}
        if industry is None:
            rows = (self.row(area, j) for j in range(len(self.industries)))
            return {**out, "rows": [r for r in rows if r["stores"] or r["closed_1y"]]}
        if industry not in self.industries:
            return {"problem": "이 업종은 상권 통계에 없어요."}
        j = self.industries.index(industry)
        return {**out, "industry": self.row(area, j), "history": self.history(area, j)}
