"""100개 업종 매핑표 생성. 사용: python pipeline/build_industry_map.py → pipeline/industries.csv

tier: A = 인허가 기록으로 점포 모델 (데이터 확인 전이면 status에 표시), B = 상권 통계만
match: 직접 = 데이터셋이 업종과 거의 같음, 부분 = 업태 필터 필요하거나 범위가 다름
"""
import csv
import zipfile
from pathlib import Path

from profile_data import RAW, read_csv

OUT = Path(__file__).with_name("industries.csv")
GENERAL, REST, BEAUTY = "OA-16094", "OA-23059", "OA-16063"

# 업종명: (데이터셋 ID(;), match, 필터/메모)
TIER_A = {
    "한식음식점": (GENERAL, "부분", "업태 한식 계열. '기타' 처리 필요"),
    "일식음식점": (GENERAL, "부분", "업태 일식 계열"),
    "중식음식점": (GENERAL, "직접", "업태 중국식"),
    "양식음식점": (GENERAL, "부분", "업태 경양식 등"),
    "분식전문점": (GENERAL, "부분", "업태 분식"),
    "호프-간이주점": (GENERAL, "부분", "업태 호프/통닭, 정종/대포집/소주방"),
    "치킨전문점": (f"{GENERAL};{REST}", "부분", "상호명으로 분류"),
    "커피-음료": (f"{REST};{GENERAL}", "부분", "업태 커피숍, 다방, 전통찻집, 까페"),
    "패스트푸드점": (f"{REST};{GENERAL}", "부분", "업태 패스트푸드"),
    "제과점": (f"OA-16084;{REST}", "부분", "제과점영업 + 업태 과자점"),
    "미용실": (BEAUTY, "직접", "업태 일반미용업"),
    "네일숍": (BEAUTY, "직접", "업태 네일아트업"),
    "피부관리실": (BEAUTY, "직접", "업태 피부미용업"),
    "세탁소": ("OA-16065", "직접", ""),
    "여관": ("OA-16044", "부분", "숙박업"),
    "게스트하우스": ("OA-16045;OA-16047", "부분", "외국인관광도시민박, 한옥체험"),
    "노래방": ("OA-16037", "직접", ""),
    "PC방": ("OA-16018", "직접", ""),
    "전자게임장": ("OA-16019;OA-16020", "부분", "일반·청소년 게임제공업"),
    "당구장": ("OA-16133", "직접", ""),
    "골프연습장": ("OA-16131", "직접", ""),
    "스포츠클럽": ("OA-16142;OA-16138", "부분", "체력단련장, 종합체육시설"),
    "스포츠 강습": ("OA-16141;OA-16135", "부분", "체육도장, 무도학원만 해당"),
    "DVD방": ("OA-16041;OA-16038", "부분", "비디오물 시청제공·감상실"),
    "일반의원": ("OA-16480", "부분", "의원 데이터에서 종별 구분 필요"),
    "치과의원": ("OA-16480", "부분", "의원 데이터에서 종별 구분 필요"),
    "한의원": ("OA-16480", "부분", "의원 데이터에서 종별 구분 필요"),
    "동물병원": ("OA-16007", "직접", ""),
    "의약품": ("OA-16484", "부분", "약국"),
    "안경": ("OA-16490", "직접", ""),
    "의료기기": ("OA-16488", "부분", "의료기기 판매(임대)업"),
    "육류판매": ("OA-16071", "부분", "축산판매업"),
    "여행사": ("OA-16049;OA-16050;OA-16051", "부분", "국내·국내외·종합여행업"),
    "건축물청소": ("OA-16119", "부분", "건물위생관리업"),
    "주유소": ("OA-16110", "부분", "석유판매업 중 주유소 필터"),
    "애완동물": ("OA-16011", "부분", "동물판매업"),
    "반찬가게": ("OA-16085", "부분", "즉석판매제조가공업 중 상호에 '반찬'"),
}
DOWNLOADED = {GENERAL, REST, BEAUTY}
# B층 중 다른 출처를 더 확인해 볼 업종
B_NOTES = {
    "일반교습학원": "교육청 학원 데이터에 폐원일이 있는지 확인",
    "외국어학원": "교육청 학원 데이터에 폐원일이 있는지 확인",
    "예술학원": "교육청 학원 데이터에 폐원일이 있는지 확인",
    "컴퓨터학원": "교육청 학원 데이터에 폐원일이 있는지 확인",
    "독서실": "교육청 학원 데이터 확인",
    "부동산중개업": "OA-15550 중개업소 정보에 폐업 이력이 있는지 확인",
    "자동차수리": "서울 전체 정비업 인허가 목록을 찾지 못함",
}


def main():
    with zipfile.ZipFile(RAW / "store_area_2024.zip") as z, z.open(z.infolist()[0]) as f:
        df = read_csv(f)
    codes = df[["서비스_업종_코드", "서비스_업종_코드_명"]].drop_duplicates().sort_values("서비스_업종_코드")
    names = set(codes.iloc[:, 1])
    unknown = (set(TIER_A) | set(B_NOTES)) - names
    assert not unknown, f"상권 데이터에 없는 업종명: {unknown}"

    groups = {"CS1": "외식", "CS2": "서비스", "CS3": "소매"}
    rows = []
    for code, name in codes.itertuples(index=False):
        ids, match, note = TIER_A.get(name, ("", "", B_NOTES.get(name, "")))
        if not ids:
            tier, status = "B", "추가확인" if name in B_NOTES else "확정"
        else:
            tier = "A후보"
            status = "수령" if set(ids.split(";")) <= DOWNLOADED else "미수령"
        rows.append([code, name, groups[code[:3]], tier, ids, match, status, note])

    with OUT.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["code", "name", "group", "tier", "datasets", "match", "status", "note"])
        w.writerows(rows)

    for g in groups.values():
        sub = [r for r in rows if r[2] == g]
        print(g, len(sub), "A후보", sum(r[3] == "A후보" for r in sub))
    a = [r for r in rows if r[3] == "A후보"]
    need = {i for r in a for i in r[4].split(";")} - DOWNLOADED
    print("A후보", len(a), "/ 직접", sum(r[5] == "직접" for r in a), "/ 부분", sum(r[5] == "부분" for r in a))
    print("이미 받은 데이터만으로:", sum(r[6] == "수령" for r in a), "/ 추가로 받을 데이터셋", len(need))
    print("B", len(rows) - len(a), "/ 추가확인", sum(r[6] == "추가확인" for r in rows))


if __name__ == "__main__":
    main()
