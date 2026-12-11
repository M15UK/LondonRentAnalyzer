"""Loads the trained pipeline and turns a validated request into a prediction."""
import json

import joblib
import numpy as np
import pandas as pd

from rent_analyzer.features import AMENITY_RULES, distance_to_centre_km
from rent_analyzer.neighbours import MODEL_COLUMNS
from rent_analyzer.pricing import BandSettings, judge_price


AMENITY_LABELS = {
    "wifi": "Wifi", "kitchen": "Kitchen", "washer": "Washer", "dryer": "Dryer",
    "air_conditioning": "Air conditioning", "workspace": "Dedicated workspace",
    "free_parking": "Free parking", "self_check_in": "Self check-in", "tv": "TV", "gym": "Gym",
}


class UnknownOption(ValueError):
    """Raised when a request uses a borough or category the model has never seen."""


class PriceModel:
    def __init__(self, model_dir):
        self.pipeline = joblib.load(model_dir / "price_model.joblib")
        self.card = json.loads((model_dir / "model_card.json").read_text())
        self.reference = json.loads((model_dir / "reference.json").read_text())
        band = self.card["fair_band"]
        low, high = self.card["price_range_gbp"]
        self.band = BandSettings(
            lower_factor=band["lower_factor"], upper_factor=band["upper_factor"],
            min_price=low, max_price=high,
            cheap_limit=self.reference["cheap_price_limit"],
            expensive_limit=self.reference["expensive_price_limit"],
        )

    @property
    def version(self):
        return f"{self.card['model_name']} {self.card['version']}"

    def options(self):
        return {
            "boroughs": self.card["boroughs"],
            "room_types": self.card["room_types"],
            "property_groups": self.card["property_groups"],
            "amenities": [{"key": key, "label": AMENITY_LABELS.get(key, key)}
                          for key in AMENITY_RULES],
            "model": {"name": self.card["model_name"], "version": self.card["version"],
                      "test_mae_gbp": self.card["test_set"]["MAE £"],
                      "data_source": self.card["data_source"]},
        }

    def _check_options(self, listing):
        for field, allowed in [("borough", "boroughs"), ("room_type", "room_types"),
                               ("property_group", "property_groups")]:
            if listing[field] not in self.card[allowed]:
                raise UnknownOption(f"Unknown {field.replace('_', ' ')}: {listing[field]}")

    def build_features(self, listing):
        """Describe the listing exactly as the training data did."""
        self._check_options(listing)
        centre = self.reference["boroughs"][listing["borough"]]
        lat = listing["latitude"] if listing["latitude"] is not None else centre["latitude"]
        lon = listing["longitude"] if listing["longitude"] is not None else centre["longitude"]
        ticked = set(listing["amenities"])
        row = {
            **{k: listing[k] for k in [
                "accommodates", "bedrooms", "beds", "bathrooms", "minimum_nights",
                "availability_365", "number_of_reviews", "calculated_host_listings_count",
                "amenities_count", "borough", "room_type", "property_group"]},
            # Missing scores stay empty; the pipeline fills them with the training median
            "review_scores_rating": listing["review_scores_rating"],
            "review_scores_location": listing["review_scores_location"],
            "review_scores_value": listing["review_scores_value"],
            "distance_to_centre_km": distance_to_centre_km(lat, lon),
            "bath_shared": int(listing["bath_shared"]),
            "host_is_superhost": int(listing["host_is_superhost"]),
            "has_reviews": int(listing["number_of_reviews"] > 0),
            **{f"has_{name}": int(name in ticked) for name in AMENITY_RULES},
            # The improved model also uses the exact location, for the nearby prices
            "latitude": lat,
            "longitude": lon,
        }
        frame = pd.DataFrame([row])[MODEL_COLUMNS]
        score_columns = ["review_scores_rating", "review_scores_location", "review_scores_value"]
        frame[score_columns] = frame[score_columns].astype(float)
        return frame

    def predict_price(self, listing):
        log_price = self.pipeline.predict(self.build_features(listing))[0]
        return float(np.expm1(log_price))

    def analyse(self, listing):
        predicted = self.predict_price(listing)
        return judge_price(listing["current_price"], predicted, listing["room_type"], self.band)

    def market(self, borough):
        info = self.reference["boroughs"].get(borough)
        if info is None:
            raise UnknownOption(f"Unknown borough: {borough}")
        return {"borough": borough, "median_price": info["median_price"],
                "listings": info["listings"], "snapshot_date": self.reference["snapshot_date"]}
