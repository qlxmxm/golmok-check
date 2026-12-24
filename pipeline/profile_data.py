"""0단계 데이터 점검. 사용: python pipeline/profile_data.py > data/profile.txt"""
import zipfile
from pathlib import Path

import pandas as pd
from pyproj import Transformer

RAW = Path(__file__).resolve().parents[1] / "data" / "raw"
LICENSE = {"일반음식점": "general_restaurant", "휴게음식점": "rest_restaurant", "미용업": "beauty"}


def read_csv(src):
    try:
        return pd.read_csv(src, encoding="cp949", dtype=str, low_memory=False)
    except UnicodeDecodeError:
        if hasattr(src, "seek"):
            src.seek(0)
        return pd.read_csv(src, encoding="cp949", encoding_errors="replace", dtype=str, low_memory=False)


def pct(x):
    return f"{x * 100:.1f}%"


def norm(s):
    return s.fillna("").str.replace(r"[\s\(\),\.\-·]", "", regex=True)


def profile_license(label, name):
    df = read_csv(RAW / f"{name}.csv").apply(lambda c: c.str.strip())
    df = df.replace("", pd.NA)
    n = len(df)
    print(f"\n===== {label}: {n:,}건, 열 {len(df.columns)}개")
    print("열(채워진 비율):", ", ".join(f"{c}={pct(df[c].notna().mean())}" for c in df.columns))
    print("관리번호 중복:", int(df["관리번호"].duplicated().sum()))
    print("영업상태:", df.groupby(["영업상태명", "상세영업상태명"], dropna=False).size().to_dict())

    opened = pd.to_datetime(df["인허가일자"], errors="coerce")
    closed = pd.to_datetime(df["폐업일자"], errors="coerce")
    is_closed = df["영업상태명"].eq("폐업")
    print("인허가일자 결측/오류:", pct(opened.isna().mean()), "범위:", opened.min(), "~", opened.max())
    print("폐업 상태 중 폐업일자 있음:", pct(closed[is_closed].notna().mean()))
    print("폐업이 아닌데 폐업일자 있음:", int(closed[~is_closed].notna().sum()))
    print("폐업일 < 인허가일:", int((closed < opened).sum()))

    years = opened.dt.year
    recent = years.between(2010, 2026)
    print("연도별 개업:", years[recent].value_counts().sort_index().astype(int).to_dict())
    lived = (closed - opened).dt.days
    mature = opened.between("2010-01-01", "2023-12-22")
    y = is_closed & (lived <= 36 * 30.4375)
    print("36개월 내 폐업률(개업연도별):", {int(k): pct(v) for k, v in y[mature].groupby(years[mature]).mean().items()})

    area = pd.to_numeric(df["소재지면적"], errors="coerce")
    x = pd.to_numeric(df["좌표정보(X)"], errors="coerce")
    yy = pd.to_numeric(df["좌표정보(Y)"], errors="coerce")
    tf = Transformer.from_crs("EPSG:5174", "EPSG:4326", always_xy=True)
    lon, lat = tf.transform(x.to_numpy(), yy.to_numpy())
    has = x.notna() & yy.notna()
    in_seoul = has & pd.Series(lat, index=df.index).between(37.41, 37.72) & pd.Series(lon, index=df.index).between(126.76, 127.19)
    for tag, m in (("전체", pd.Series(True, index=df.index)), ("2010년 이후 개업", opened >= "2010-01-01")):
        print(f"[{tag}] 면적 결측/0: {pct((area[m].isna() | (area[m] <= 0)).mean())}, "
              f"좌표 결측: {pct((~has[m]).mean())}, 좌표가 서울 범위 밖: {pct((has[m] & ~in_seoul[m]).mean())}, "
              f"지번주소 결측: {pct(df.loc[m, '지번주소'].isna().mean())}, "
              f"도로명주소 결측: {pct(df.loc[m, '도로명주소'].isna().mean())}")
    addr = df["지번주소"].fillna(df["도로명주소"]).fillna("")
    print("서울 주소 아님:", pct((~addr.str.startswith("서울")).mean()))
    print("업태 상위:", df["업태구분명"].value_counts().head(12).to_dict())

    # 재허가·승계 의심: 같은 주소(지번, 층·호 포함)에서 폐업 전후 30일 안에 새 인허가
    w = pd.DataFrame({"a": norm(df["지번주소"]), "nm": norm(df["사업장명"]), "o": opened, "c": closed})
    new = w[(w.a != "") & w.o.between("2010-01-01", "2026-12-23")].reset_index()
    old = w[(w.a != "") & w.c.notna()].reset_index()
    m = new.merge(old, on="a", suffixes=("", "_prev"))
    m = m[(m["index"] != m["index_prev"]) & ((m.o - m.c_prev).dt.days.abs() <= 30)]
    print(f"2010년 이후 개업 {len(new):,}건 중 같은 지번주소에서 ±30일 내 폐업 있음: "
          f"{pct(m['index'].nunique() / len(new))}, 그중 상호까지 같음: "
          f"{pct(m.loc[m.nm == m.nm_prev, 'index'].nunique() / len(new))}")


def profile_store_area():
    for path in sorted(RAW.glob("store_area_*.zip")):
        with zipfile.ZipFile(path) as z:
            for info in z.infolist():
                with z.open(info) as f:
                    df = read_csv(f)
                q = df.columns[0]
                print(f"\n{path.name}: {len(df):,}행, 분기 {sorted(df[q].unique())}")
                print("  열:", list(df.columns))
                codes = [c for c in df.columns if "업종" in c and "명" in c]
                areas = [c for c in df.columns if "상권" in c and "코드" in c and "구분" not in c and "명" not in c]
                if codes and areas:
                    print(f"  상권 {df[areas[0]].nunique():,}곳, 업종 {df[codes[0]].nunique()}개")


if __name__ == "__main__":
    for label, name in LICENSE.items():
        profile_license(label, name)
    profile_store_area()
