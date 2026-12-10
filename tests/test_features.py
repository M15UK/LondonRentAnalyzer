import pytest

from rent_analyzer.features import (
    amenity_flags,
    distance_to_centre_km,
    parse_amenities,
    parse_bathrooms,
    parse_price,
)


@pytest.mark.parametrize("text, expected", [
    ("$267.50", 267.5),
    ("$1,234.00", 1234.0),
    (None, None),
    (float("nan"), None),
    ("£100", 100.0),
    ("abc", None),
])
def test_parse_price(text, expected):
    assert parse_price(text) == expected


@pytest.mark.parametrize("text, expected", [
    ("1 bath", (1.0, False)),
    ("1.5 shared baths", (1.5, True)),
    ("Half-bath", (0.5, False)),
    ("Shared half-bath", (0.5, True)),
    ("0 baths", (0.0, False)),
    (None, (None, None)),
])
def test_parse_bathrooms(text, expected):
    assert parse_bathrooms(text) == expected


def test_parse_amenities_handles_bad_json():
    assert parse_amenities('["Wifi", "Kitchen"]') == ["Wifi", "Kitchen"]
    assert parse_amenities("not json") == []
    assert parse_amenities(None) == []


def test_amenity_flags_handle_host_wording():
    flags = amenity_flags([
        "Fast wifi – 73 Mbps", "Kitchenette", "HDTV with Netflix",
        "Free washer – In unit", "Hair dryer", "Free street parking", "Gym nearby",
    ])
    assert flags["has_wifi"] == 1
    assert flags["has_kitchen"] == 0
    assert flags["has_tv"] == 1
    assert flags["has_washer"] == 1
    assert flags["has_dryer"] == 0
    assert flags["has_free_parking"] == 1
    assert flags["has_gym"] == 0


def test_amenity_flags_reject_look_alikes():
    flags = amenity_flags(["Dishwasher", "Pocket wifi", "Paid parking on premises"])
    assert flags["has_washer"] == 0
    assert flags["has_wifi"] == 0
    assert flags["has_free_parking"] == 0


def test_distance_to_centre():
    assert distance_to_centre_km(51.5074, -0.1278) == pytest.approx(0.0, abs=1e-9)
    # Roehampton campus is roughly 9 to 10 km south west of Charing Cross
    assert 8 < distance_to_centre_km(51.4566, -0.2425) < 11
