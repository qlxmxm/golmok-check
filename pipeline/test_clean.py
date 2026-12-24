import pandas as pd

from clean import add_outcome, add_uid, is_mall, labels, merge_chains, neighborhood
from industry_coverage import is_chicken


def stores(*rows):
    df = pd.DataFrame(rows, columns=["open", "end", "status"])
    df["open"], df["end"] = pd.to_datetime(df["open"]), pd.to_datetime(df["end"])
    return df.assign(x=0.0, y=0.0)


def test_outcome_and_label():
    raw = pd.DataFrame({
        "영업상태명": ["폐업", "영업/정상", "취소/말소/만료/정지/중지", "취소/말소/만료/정지/중지",
                  "제외/삭제/전출", "취소/말소/만료/정지/중지"],
        "상세영업상태명": ["폐업", "영업", "직권말소", "영업정지", "전출", "등록취소"],
        "폐업일자": ["2021-01-01", None, None, None, "2021-01-01", None],
        "인허가취소일자": [None, None, "2021-01-01", None, None, None],
    })
    df = add_outcome(raw).assign(open=pd.Timestamp("2020-01-01"))
    assert list(df.status) == ["closed", "open", "closed", "open", "moved", "unknown"]
    y = labels(df)
    assert y.iloc[:4].tolist() == [1, 0, 1, 0]
    assert y.iloc[4:].isna().all()


def test_neighborhood_ignores_the_future():
    universe = stores(
        ("2019-01-01", None, "open"),            # 개업일에 영업 중
        ("2019-01-01", "2019-06-01", "closed"),  # 직전 1년 폐업
        ("2019-05-01", "2025-01-01", "closed"),  # 당시엔 영업 중, 폐업은 미래
        ("2021-01-01", None, "open"),            # 미래 개업
        ("2020-01-01", None, "open"),            # 같은 날 개업(자기 자신 포함) 제외
    )
    out = neighborhood(stores(("2020-01-01", None, "open")), universe).iloc[0]
    assert (out.n_open, out.n_new_1y, out.n_closed_1y) == (2, 3, 1)


def test_merge_chains():
    df = stores(("2018-01-01", "2020-01-01", "closed"), ("2020-01-10", None, "open"),
                ("2018-01-01", "2019-01-01", "closed"), ("2020-01-01", None, "open"))
    df["지번주소"] = ["서울 A 1", "서울 A 1", "서울 B 2", "서울 B 2"]
    df["사업장명"] = ["가게", "가게", "빵집", "빵집"]
    out = merge_chains(df)
    assert len(out) == 3  # A만 합쳐짐 (B는 1년 간격)
    merged = out[out["지번주소"] == "서울 A 1"].iloc[0]
    assert merged.status == "open" and merged.open == pd.Timestamp("2018-01-01")


def test_bbq_grill_is_not_chicken():
    df = pd.DataFrame({"사업장명": ["BBQ 갈현점", "BBQ참숯바베큐", "교촌치킨"], "업태구분명": ["호프/통닭"] * 3})
    assert is_chicken(df).tolist() == [True, False, True]


def test_same_number_in_different_districts_is_kept():
    df = pd.DataFrame({"개방자치단체코드": ["1", "2", "2"], "관리번호": ["A", "A", "A"]})
    assert len(add_uid(df)) == 2


def test_mall_address():
    df = pd.DataFrame({"지번주소": ["서울 중구 롯데백화점 지하1층", "서울 구로구 스마트빌 1층", "서울 마포구 이마트 마포점",
                                "서울 송파구 잠실동 롯데월드몰", "서울 강남구 역삼동 1", None],
                       "도로명주소": [None, None, None, None, None, "서울 영등포구 타임스퀘어"]})
    assert is_mall(df).tolist() == [True, False, True, True, False, True]
