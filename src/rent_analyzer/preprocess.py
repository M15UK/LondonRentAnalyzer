"""Model input columns and the preprocessing pipeline.

The imputer, scaler and encoder live inside one ColumnTransformer so they are
fitted on training folds only. Fitting them on the whole dataset first would
leak information from the test data into training.
"""
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

TARGET = "log_price"

NUMERIC_FEATURES = [
    "accommodates",
    "bedrooms",
    "beds",
    "bathrooms",
    "minimum_nights",
    "availability_365",
    "number_of_reviews",
    "review_scores_rating",
    "review_scores_location",
    "review_scores_value",
    "calculated_host_listings_count",
    "amenities_count",
    "distance_to_centre_km",
]

BINARY_FEATURES = [
    "bath_shared",
    "host_is_superhost",
    "has_reviews",
    "has_wifi",
    "has_kitchen",
    "has_washer",
    "has_dryer",
    "has_air_conditioning",
    "has_workspace",
    "has_free_parking",
    "has_self_check_in",
    "has_tv",
    "has_gym",
]

CATEGORICAL_FEATURES = ["borough", "room_type", "property_group"]

ALL_FEATURES = NUMERIC_FEATURES + BINARY_FEATURES + CATEGORICAL_FEATURES


def build_preprocessor(features=None):
    """Impute and scale numbers, pass flags through, one-hot encode categories.

    `features` limits the columns used, which lets the notebooks test how the
    models cope with fewer features. By default every feature is used.
    """
    chosen = set(features) if features is not None else set(ALL_FEATURES)
    numeric = Pipeline([
        ("impute", SimpleImputer(strategy="median")),
        ("scale", StandardScaler()),
    ])
    categorical = OneHotEncoder(handle_unknown="ignore", sparse_output=False)
    parts = [
        ("numeric", numeric, [c for c in NUMERIC_FEATURES if c in chosen]),
        ("binary", "passthrough", [c for c in BINARY_FEATURES if c in chosen]),
        ("categorical", categorical, [c for c in CATEGORICAL_FEATURES if c in chosen]),
    ]
    return ColumnTransformer([part for part in parts if part[2]])
