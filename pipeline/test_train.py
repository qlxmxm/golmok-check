import numpy as np
import pandas as pd

from train import calibrate, fit_offsets, hide_area_missing, split, to_grade


def test_split_is_time_ordered():
    train, valid, test = split(pd.DataFrame({"open_year": [2015, 2020, 2021, 2022, 2023]}))
    assert train.open_year.max() < valid.open_year.min() <= valid.open_year.max() < test.open_year.min()


def test_area_missing_is_filled_from_train_only():
    df = pd.DataFrame({"industry": ["a"] * 40 + ["b"] * 2, "area": [10.0] * 35 + [None] * 5 + [None, 7.0]})
    out = hide_area_missing(df, train=df.iloc[:35])
    assert (out.area.iloc[:40] == 10.0).all()
    assert out.area.iloc[40:].isna().all()  # 학습 값이 없는 업종은 전부 결측


def test_absolute_grades():
    assert to_grade(np.array([0.1, 0.249, 0.25, 0.399, 0.40, 0.9])).tolist() == ["안정", "안정", "보통", "보통", "주의", "주의"]


def test_calibration_matches_actual_rate():
    industry = np.array(["a"] * 100)
    p = np.linspace(0.3, 0.7, 100)
    y = np.array([1] * 10 + [0] * 90)
    offsets = fit_offsets(industry, p, y)
    assert abs(calibrate(industry, p, offsets).mean() - 0.10) < 1e-6
