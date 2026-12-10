import pytest

from rent_analyzer.pricing import FAIR, OVER, UNDER, BandSettings, judge_price

BAND = BandSettings(lower_factor=0.825, upper_factor=1.179, min_price=37, max_price=1275,
                    cheap_limit=89, expensive_limit=311)


@pytest.mark.parametrize("current, expected", [
    (123, UNDER),   # below 150 x 0.825 = 123.75
    (124, FAIR),    # just inside the lower edge
    (150, FAIR),    # equal to the prediction
    (176, FAIR),    # just inside the upper edge (150 x 1.179 = 176.85)
    (177, FAIR),    # the range is shown as £124 to £177, so £177 is still fair
    (178, OVER),    # above the upper edge
])
def test_fair_band_edges(current, expected):
    assert judge_price(current, 150, "Entire home/apt", BAND).verdict == expected


def test_verdict_matches_the_range_shown_to_the_user():
    result = judge_price(102, 124.01, "Entire home/apt", BAND)
    assert result.verdict == FAIR
    assert "£102 to £146" in result.message


def test_suggested_range_and_difference():
    result = judge_price(100, 150, "Entire home/apt", BAND)
    assert result.fair_low == pytest.approx(123.75)
    assert result.fair_high == pytest.approx(176.85)
    assert result.difference_pct == pytest.approx(-33.3)
    assert "£124 and £177" in result.message


def test_no_warnings_for_a_typical_listing():
    assert judge_price(160, 150, "Entire home/apt", BAND).warnings == []


def test_warnings_for_risky_cases():
    shared = judge_price(60, 60, "Shared room", BAND)
    assert any("shared rooms" in w for w in shared.warnings)
    assert any("cheapest listings" in w for w in shared.warnings)

    outside = judge_price(2000, 500, "Entire home/apt", BAND)
    assert any("outside" in w for w in outside.warnings)
    assert any("most expensive" in w for w in outside.warnings)
    assert any("very far" in w for w in outside.warnings)


def test_rejects_non_positive_prices():
    with pytest.raises(ValueError):
        judge_price(0, 150, "Entire home/apt", BAND)
