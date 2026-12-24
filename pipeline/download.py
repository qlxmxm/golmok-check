"""서울 열린데이터광장에서 0단계 원본 데이터를 받는다.

사용: python pipeline/download.py  (pipeline/requirements.txt 설치 후)
저장: data/raw/  (git 제외). 이미 있는 파일은 건너뛴다.
"""
import csv
import sys
import urllib.parse
import urllib.request
from pathlib import Path

import truststore

truststore.inject_into_ssl()  # OS 인증서 저장소로 검증 (검증은 끄지 않음)

RAW = Path(__file__).resolve().parents[1] / "data" / "raw"
PAGE = "https://data.seoul.go.kr/dataList/{}/S/1/datasetView.do"
CSV_URL = "https://datafile.seoul.go.kr/bigfile/iot/sheet/csv/download.do"
FILE_URL = "https://datafile.seoul.go.kr/bigfile/iot/inf/nio_download.do?&useCache=false"

LICENSE_SETS = {
    "OA-16094": "general_restaurant.csv",
    "OA-23059": "rest_restaurant.csv",
    "OA-16063": "beauty.csv",
    "OA-16043": "OA-16043.csv",  # 관광숙박업 (점포 수 추이만, 모델에는 미사용)
}


def add_mapped_sets():
    """industries.csv 의 A후보 데이터셋 중 아직 목록에 없는 것을 추가한다."""
    path = Path(__file__).with_name("industries.csv")
    if not path.exists():
        return
    with path.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            for inf_id in filter(None, row["datasets"].split(";")):
                LICENSE_SETS.setdefault(inf_id, f"{inf_id}.csv")


# 점포-상권 zip: 페이지의 downloadFile(seq) 번호
STORE_ZIPS = {"16": 2021, "17": 2022, "18": 2023, "19": 2024, "20": 2025}
# 상권 영역(경계) zip
AREA_ZIP = {"infId": "OA-15560", "seqNo": "", "seq": "5", "infSeq": "3"}


def sheet_fields(inf_id):
    """페이지의 CSV 내려받기 폼(frmSheet)과 같은 값. 폼은 JS가 만들어 HTML에는 없다."""
    return {
        "srvType": "S", "infId": inf_id, "serviceKind": "1", "pageNo": "1",
        "ssUserId": "SAMPLE_VIEW", "strWhere": "", "strOrderby": "",
        "filterCol": "필터선택", "txtFilter": "",
    }


def request(url, data=None, referer=None):
    headers = {"User-Agent": "Mozilla/5.0 (data-download script)"}
    if referer:
        headers["Referer"] = referer
    body = urllib.parse.urlencode(data).encode() if data else None
    return urllib.request.urlopen(urllib.request.Request(url, body, headers), timeout=600)


def save(response, path):
    part = path.with_suffix(path.suffix + ".part")
    size = 0
    with response, part.open("wb") as f:
        while chunk := response.read(1 << 20):
            f.write(chunk)
            size += len(chunk)
    head = part.read_bytes()[:200].lstrip().lower() if size < 1 << 20 else b""
    if size == 0 or head.startswith(b"<"):
        raise RuntimeError(f"데이터가 아닌 응답: {part} ({size} bytes)")
    part.replace(path)
    print(f"{path.name}: {size / 1e6:.1f} MB")


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    failed = []
    add_mapped_sets()

    for inf_id, name in LICENSE_SETS.items():
        path = RAW / name
        if path.exists():
            continue
        try:
            page = PAGE.format(inf_id)
            save(request(CSV_URL, sheet_fields(inf_id), page), path)
        except Exception as e:
            failed.append((name, e))

    for seq, year in STORE_ZIPS.items():
        path = RAW / f"store_area_{year}.zip"
        if path.exists():
            continue
        try:
            data = {"infId": "OA-15577", "seqNo": "", "seq": seq, "infSeq": "3"}
            save(request(FILE_URL, data, PAGE.format("OA-15577")), path)
        except Exception as e:
            failed.append((path.name, e))

    path = RAW / "trade_area.zip"
    if not path.exists():
        try:
            save(request(FILE_URL, AREA_ZIP, PAGE.format(AREA_ZIP["infId"])), path)
        except Exception as e:
            failed.append((path.name, e))

    for name, e in failed:
        print(f"실패 {name}: {e}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
