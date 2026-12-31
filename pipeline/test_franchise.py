import pandas as pd

from franchise import brands, same_name_counts


def test_brand_drops_branch_name():
    assert brands(["빽다방 화곡역점", "빽다방화곡점", "빽다방", "(주)빽다방 신정점", "우리분식"]) == [
        "빽다방"] * 4 + ["우리분식"]


def test_counts_only_earlier_open_stores_at_other_addresses():
    t = pd.Timestamp
    rows = [("a", "빽다방 가점", "1", "2015-01-01", None),
            ("b", "빽다방 나점", "2", "2016-01-01", "2016-06-01"),  # 대상 개업 전에 닫음
            ("c", "빽다방 다점", "3", "2020-01-01", None),          # 대상보다 나중
            ("d", "빽다방 라점", "4", "2015-05-01", None)]          # 대상과 같은 주소
    universe = pd.DataFrame([(u, n, a, t(o), t(e) if e else pd.NaT) for u, n, a, o, e in rows],
                            columns=["uid", "사업장명", "지번주소", "open", "end"])
    target = pd.DataFrame([("z", "빽다방 마점", "4", t("2018-01-01"), pd.NaT)], columns=universe.columns)
    assert same_name_counts(target, universe).tolist() == [1]
