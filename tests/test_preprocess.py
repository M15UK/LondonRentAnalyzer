import numpy as np
import pandas as pd

from rent_analyzer.preprocess import (
    ALL_FEATURES,
    BINARY_FEATURES,
    NUMERIC_FEATURES,
    build_preprocessor,
)


def _sample(rows=6):
    rng = np.random.default_rng(0)
    data = {c: rng.normal(size=rows) for c in NUMERIC_FEATURES}
    data.update({c: rng.integers(0, 2, size=rows) for c in BINARY_FEATURES})
    data.update({
        "borough": ["Camden", "Sutton"] * (rows // 2),
        "room_type": ["Entire home/apt", "Private room"] * (rows // 2),
        "property_group": ["Entire rental unit", "Other"] * (rows // 2),
    })
    frame = pd.DataFrame(data)
    frame.loc[0, "review_scores_rating"] = np.nan
    return frame


def test_full_preprocessor_scales_imputes_and_encodes():
    frame = _sample()
    out = build_preprocessor().fit_transform(frame[ALL_FEATURES])
    # 13 numeric + 13 flags + 2 values for each of the 3 categories
    assert out.shape == (6, len(NUMERIC_FEATURES) + len(BINARY_FEATURES) + 6)
    assert not np.isnan(out).any()
    assert np.allclose(out[:, :len(NUMERIC_FEATURES)].mean(axis=0), 0, atol=1e-9)


def test_feature_subset_uses_only_chosen_columns():
    frame = _sample()
    subset = ["accommodates", "bedrooms", "room_type"]
    out = build_preprocessor(subset).fit_transform(frame[subset])
    assert out.shape == (6, 2 + 2)


def test_unknown_borough_is_ignored_not_an_error():
    frame = _sample()
    pre = build_preprocessor().fit(frame[ALL_FEATURES])
    new = frame[ALL_FEATURES].head(1).copy()
    new["borough"] = "Not a borough"
    assert pre.transform(new).shape[1] == pre.transform(frame[ALL_FEATURES]).shape[1]
