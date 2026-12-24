"""CSV/엑셀 일괄 평가. 파일 내용은 메모리에서만 읽고 저장하지 않는다."""
import csv
import io
import re
import zipfile

from openpyxl import load_workbook

MAX_ROWS = 50
MAX_BYTES = 1_000_000
MAX_UNZIPPED = 20_000_000  # 압축을 풀면 아주 커지는 파일 방지
MAX_SCAN = 1000            # 빈 줄을 포함해 훑는 최대 줄 수

HEADERS = {
    "name": ("이름", "상호", "상호명", "점포명", "매물명", "name"),
    "address": ("주소", "지번주소", "소재지", "address"),
    "lat": ("위도", "lat", "latitude"),
    "lon": ("경도", "lon", "lng", "longitude"),
    "industry": ("업종", "업종명", "industry"),
    "area": ("면적", "면적(㎡)", "면적(m2)", "area"),
}
ALIASES = {"카페": "커피-음료", "커피": "커피-음료"}


class BatchError(ValueError):
    """파일 전체를 처리할 수 없을 때. 메시지는 사용자에게 그대로 보여 준다."""


def cell(value):
    return "" if value is None else str(value).strip()


def read_table(content):
    """빈 줄을 뺀 행 목록. 엑셀인지 CSV인지는 내용으로 판단한다."""
    if len(content) > MAX_BYTES:
        raise BatchError("파일이 너무 커요. 1MB 이하로 올려 주세요.")
    if content[:2] == b"PK":
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as z:
                if sum(i.file_size for i in z.infolist()) > MAX_UNZIPPED:
                    raise BatchError("엑셀 파일의 내용이 너무 커요.")
            book = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
            source = book.worksheets[0].iter_rows(values_only=True, max_row=MAX_SCAN)
            return collect(source)
        except BatchError:
            raise
        except Exception as e:
            raise BatchError("엑셀 파일을 읽지 못했어요. xlsx 또는 CSV 파일인지 확인해 주세요.") from e
    for encoding in ("utf-8-sig", "cp949"):  # 한글 엑셀이 저장한 CSV 는 cp949 인 경우가 많다
        try:
            text = content.decode(encoding)
        except UnicodeDecodeError:
            continue
        if "\x00" in text:
            break
        try:
            return collect(csv.reader(io.StringIO(text)))
        except csv.Error:
            break
    raise BatchError("파일을 읽지 못했어요. xlsx 또는 CSV 파일인지 확인해 주세요.")


def collect(source):
    rows = []
    for i, raw in enumerate(source):
        if i >= MAX_SCAN:
            break
        values = [cell(v) for v in raw]
        if any(values):
            rows.append(values)
        if len(rows) > MAX_ROWS + 1:
            raise BatchError(f"한 번에 {MAX_ROWS}행까지만 평가해요. 나눠서 올려 주세요.")
    return rows


def parse(content):
    """[{'name':…, 'address':…, 'lat':…, 'lon':…, 'industry':…, 'area':…}]"""
    table = read_table(content)
    if len(table) < 2:
        raise BatchError("제목 줄과 평가할 행이 필요해요.")
    titles = [t.replace(" ", "").lower() for t in table[0]]
    columns = {key: titles.index(n) for key, names in HEADERS.items() for n in reversed(names) if n in titles}
    if "address" not in columns and not {"lat", "lon"} <= columns.keys():
        raise BatchError("제목 줄에 '주소' 열이나 '위도'·'경도' 열이 있어야 해요.")
    return [{key: row[i] if (i := columns.get(key)) is not None and i < len(row) else "" for key in HEADERS}
            for row in table[1:]]


def match_industry(text, industries):
    """확실한 것만 맞춘다. 모르면 None."""
    name = text.replace(" ", "")
    for candidate in (name, ALIASES.get(name), f"{name}전문점", f"{name}음식점"):
        if candidate in industries:
            return candidate
    return None


def number(text):
    try:
        return float(text.replace(",", ""))
    except ValueError:
        return None


def evaluate_row(evaluator, row, default_industry):
    """한 행 → 결과. 위치나 업종을 확신할 수 없으면 '미식별'."""
    coords = f"{row['lat']}, {row['lon']}" if row["lat"] or row["lon"] else ""
    out = {"name": row["name"], "input": " / ".join(t for t in (row["address"], coords) if t),
           "industry": row["industry"] or default_industry, "row_status": "미식별", "reason": None,
           "interpreted": None, "accuracy": None, "lat": None, "lon": None,
           "status": None, "grade": None, "sample_count": None, "reasons": [], "notes": []}

    def fail(reason):
        return {**out, "reason": reason}

    industry = match_industry(out["industry"], evaluator.industries)
    if industry is None:
        return fail(f"알 수 없는 업종이에요: {out['industry']}")
    out["industry"] = industry

    lat = lon = None
    if coords:
        lat, lon = number(row["lat"]), number(row["lon"])
        if lat is None or lon is None or not (33 <= lat <= 39 and 124 <= lon <= 132):
            return fail("좌표를 읽지 못했어요. 위도·경도를 숫자로 넣어 주세요.")
    elif not row["address"]:
        return fail("주소와 좌표가 모두 비어 있어요.")

    area = None
    if row["area"]:
        area = number(re.sub(r"(㎡|m2)$", "", row["area"]))
        if area is None or not 0 < area <= 10000:
            area = None
            out["notes"].append("면적을 읽지 못해 면적 없이 평가했어요.")

    r = evaluator.evaluate(industry, address=row["address"][:200] or None, lat=lat, lon=lon, area=area)
    if r["status"] == "unidentified":
        return fail(r["notes"][-1])
    where = r["location"]
    interpreted = where["address"] or f"{where['gu'] or ''} 좌표 {where['lat']:.5f}, {where['lon']:.5f}".strip()
    if where["accuracy"] == "동 단위":
        interpreted += " (동 가운데)"
    return {**out, "row_status": "대략 위치" if where["accuracy"] == "동 단위" else "평가됨",
            "interpreted": interpreted, "accuracy": where["accuracy"], "lat": where["lat"], "lon": where["lon"],
            "status": r["status"], "grade": r["grade"], "sample_count": r["sample_count"],
            "reasons": r["reasons"], "notes": out["notes"] + r["notes"]}


def evaluate_file(evaluator, content, default_industry):
    rows = [{"no": i, **evaluate_row(evaluator, row, default_industry)}
            for i, row in enumerate(parse(content), 1)]
    missed = sum(r["row_status"] == "미식별" for r in rows)
    return {"total": len(rows), "evaluated": len(rows) - missed, "unidentified": missed,
            "graded": sum(r["grade"] is not None for r in rows), "rows": rows}
