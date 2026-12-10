"""Feature engineering shared by the training notebooks and the web app.

Keeping these rules in one place means a listing is described the same way
when the model is trained and when the app asks it for a prediction.
"""
import json
import math
import re

# Charing Cross, the traditional centre point of London
CENTRE_LAT, CENTRE_LON = 51.5074, -0.1278
EARTH_RADIUS_KM = 6371.0

# Hosts write the same amenity in thousands of ways ("Free washer – In unit",
# "HDTV with Netflix"), so each flag is an include pattern plus an exclude
# pattern for look-alikes such as "Dishwasher" or "Hair dryer".
AMENITY_RULES = {
    "wifi": (r"\bwifi\b", r"pocket wifi"),
    "kitchen": (r"^kitchen\b", None),
    "washer": (r"\bwasher\b", r"dishwasher"),
    "dryer": (r"\bdryer\b", r"hair dryer"),
    "air_conditioning": (r"\bair conditioning\b", None),
    "workspace": (r"\bworkspace\b", None),
    "free_parking": (r"\bfree\b.*\bparking\b", None),
    "self_check_in": (r"\bself check-in\b", None),
    "tv": (r"\b(hd)?tv\b", None),
    "gym": (r"\bgym\b", r"\bnearby\b"),
}
_COMPILED_RULES = {
    name: (re.compile(inc), re.compile(exc) if exc else None)
    for name, (inc, exc) in AMENITY_RULES.items()
}

_BATH_NUMBER = re.compile(r"(\d+(?:\.\d+)?)")


def _is_missing(value):
    return value is None or (isinstance(value, float) and math.isnan(value))


def parse_price(text):
    """Turn a price like '$1,234.00' into 1234.0. Returns None when missing or unreadable."""
    if _is_missing(text):
        return None
    cleaned = str(text).replace("$", "").replace("£", "").replace(",", "").strip()
    try:
        return float(cleaned) if cleaned else None
    except ValueError:
        return None


def parse_bathrooms(text):
    """Split bathrooms_text into (number of bathrooms, is_shared).

    '1.5 shared baths' -> (1.5, True), 'Half-bath' -> (0.5, False).
    Returns (None, None) when the text is missing.
    """
    if _is_missing(text):
        return None, None
    lowered = str(text).lower()
    is_shared = "shared" in lowered
    match = _BATH_NUMBER.search(lowered)
    if match:
        return float(match.group(1)), is_shared
    if "half" in lowered:
        return 0.5, is_shared
    return None, is_shared


def parse_amenities(text):
    """Read the amenities JSON list into a list of strings (empty if invalid)."""
    try:
        items = json.loads(text)
    except (TypeError, ValueError):
        return []
    return [str(item) for item in items] if isinstance(items, list) else []


def amenity_flags(amenities):
    """Return {'has_<name>': 0 or 1} for each tracked amenity.

    'Free washer – In unit' counts as a washer but 'Dishwasher' does not, and
    'Kitchenette' does not count as a full kitchen.
    """
    lowered = [a.lower() for a in amenities]
    return {
        f"has_{name}": int(any(
            include.search(a) and not (exclude and exclude.search(a))
            for a in lowered
        ))
        for name, (include, exclude) in _COMPILED_RULES.items()
    }


def distance_to_centre_km(lat, lon):
    """Great circle (haversine) distance from a point to Charing Cross in km."""
    phi1, phi2 = math.radians(CENTRE_LAT), math.radians(lat)
    d_phi = math.radians(lat - CENTRE_LAT)
    d_lambda = math.radians(lon - CENTRE_LON)
    a = (math.sin(d_phi / 2) ** 2
         + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2)
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))
