"""The nearby prices feature must never let a listing see its own price."""
import numpy as np
import pandas as pd
import pytest

from rent_analyzer.neighbours import NeighbourPrice

PRICES = np.log([100.0, 200.0, 300.0, 50.0])


def listings():
    return pd.DataFrame({
        "latitude": [51.5000, 51.5001, 51.5002, 51.6000],
        "longitude": [-0.1, -0.1, -0.1, -0.2],
        "room_type": ["Entire home/apt"] * 3 + ["Private room"],
        "accommodates": [2, 4, 6, 1],
    })


def test_training_listings_never_see_their_own_price():
    features = NeighbourPrice(k=1).fit_transform(listings(), PRICES)
    # The first listing's nearest other listing charges £200; its own £100 must not be used
    assert np.exp(features[0, 0]) == pytest.approx(200)


def test_new_listings_only_use_training_prices():
    model = NeighbourPrice(k=1).fit(listings(), PRICES)
    new = pd.DataFrame({"latitude": [51.5000], "longitude": [-0.1],
                        "room_type": ["Entire home/apt"], "accommodates": [2]})
    # Standing exactly on the first listing, its nearest training neighbour is that listing
    assert np.exp(model.transform(new)[0, 1]) == pytest.approx(100)
