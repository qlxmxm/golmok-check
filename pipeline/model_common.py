"""학습과 서비스가 함께 쓰는 모델 규칙. 서버 이미지에 scikit-learn 을 넣지 않도록 train.py 에서 분리."""
import numpy as np
import pandas as pd

CATS = ["industry", "gu"]
CUTS = [0.25, 0.40]  # 보정 확률: <25% 안정, 25~40% 보통, 40% 이상 주의
GRADES = ["안정", "보통", "주의"]


def features(df):
    return df.assign(
        same_closed_ratio=df.same_n_closed_1y / (df.same_n_open + 5),
        all_closed_ratio=df.all_n_closed_1y / (df.all_n_open + 20))


def as_category(df, levels):
    return df.assign(**{c: pd.Categorical(df[c], categories=levels[c]) for c in CATS})


def logit(p):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def shift(p, offset):
    return 1 / (1 + np.exp(-(logit(p) + offset)))


def calibrate(industry, p, offsets):
    return shift(p, np.array([offsets[n] for n in industry]))


def to_grade(p):
    return np.array(GRADES)[np.searchsorted(CUTS, p, side="right")]
