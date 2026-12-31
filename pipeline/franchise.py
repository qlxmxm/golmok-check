"""상호명으로 '같은 이름의 다른 가게 수'를 센다 (프랜차이즈 추정). 개업일 전날까지의 정보만 쓴다."""
import re
from bisect import bisect_left
from collections import defaultdict

import numpy as np
import pandas as pd


def _clean(name):
    name = re.sub(r"\(.*?\)|\[.*?\]|㈜|주식회사", " ", str(name))
    return re.sub(r"[,.\-·_'\"&]", " ", name).upper().split()


def brands(names):
    """상호에서 지점명을 뗀 이름. '빽다방 화곡역점' -> '빽다방'.

    띄어쓰기 없이 '빽다방화곡역점'처럼 쓴 상호는, 다른 상호에서 확인된 이름으로 시작하면 그 이름으로 본다.
    """
    words = [_clean(n) if isinstance(n, str) else [] for n in names]
    branch = [len(w) > 1 and w[-1].endswith("점") for w in words]
    stems = ["".join(w[:-1] if b else w) for w, b in zip(words, branch)]
    known = {s for s, b in zip(stems, branch) if b and len(s) >= 2}
    longest = max(map(len, known), default=0)
    for i, (stem, b) in enumerate(zip(stems, branch)):
        if not b and stem.endswith("점"):
            for n in range(min(len(stem) - 2, longest), 1, -1):
                if stem[:n] in known:
                    stems[i] = stem[:n]
                    break
    return stems


def same_name_counts(targets, universe):
    """대상마다 개업일 전에 문을 열어 그날 영업 중이던, 다른 주소의 같은 이름 가게 수.

    targets, universe: uid, 사업장명, 지번주소, open, end 열이 있는 표.
    """
    both = pd.concat([universe, targets]).drop_duplicates("uid")
    brand = dict(zip(both.uid, brands(both["사업장명"])))
    address = dict(zip(both.uid, both["지번주소"].fillna("").str.replace(r"\s", "", regex=True)))
    index = defaultdict(list)
    for uid, opened, end in zip(universe.uid, universe["open"], universe["end"]):
        if len(brand[uid]) >= 2 and pd.notna(opened):
            index[brand[uid]].append((opened, end, address[uid]))
    for rows in index.values():
        rows.sort(key=lambda r: r[0])
    opens = {name: [r[0] for r in rows] for name, rows in index.items()}

    out = np.zeros(len(targets), dtype=np.int32)
    for i, (uid, day) in enumerate(zip(targets.uid, targets["open"])):
        rows = index.get(brand[uid])
        if rows:
            out[i] = len({a for _, end, a in rows[:bisect_left(opens[brand[uid]], day)]
                          if a != address[uid] and (pd.isna(end) or end >= day)})
    return pd.Series(out, index=targets.index)
