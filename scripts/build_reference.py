"""Build models/reference.json, the market facts the web app needs at run time.

For each borough it stores the median listing location (used when the user does
not give exact coordinates), the median nightly price and the listing count.
It also stores the price quintile boundaries from the test set, because the
model is less accurate for the cheapest and most expensive fifth of listings.

Run from the project root:  python scripts/build_reference.py
"""
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data" / "processed"
SNAPSHOT_DATE = "2026-09-17"


def main():
    clean = pd.read_csv(PROCESSED / "london_listings_clean.csv")
    test = pd.read_csv(PROCESSED / "test.csv")

    boroughs = (
        clean.groupby("borough")
        .agg(latitude=("latitude", "median"), longitude=("longitude", "median"),
             median_price=("price", "median"), listings=("price", "size"))
        .round({"latitude": 5, "longitude": 5, "median_price": 2})
    )
    quintiles = test["price"].quantile([0.2, 0.8]).round(2)

    reference = {
        "snapshot_date": SNAPSHOT_DATE,
        "source": "Inside Airbnb London (CC BY 4.0)",
        "boroughs": boroughs.to_dict(orient="index"),
        "cheap_price_limit": float(quintiles.loc[0.2]),
        "expensive_price_limit": float(quintiles.loc[0.8]),
    }
    out = ROOT / "models" / "reference.json"
    out.write_text(json.dumps(reference, indent=2))
    print(f"Wrote {out} with {len(boroughs)} boroughs; "
          f"cheap below £{reference['cheap_price_limit']}, "
          f"expensive above £{reference['expensive_price_limit']}")


if __name__ == "__main__":
    main()
