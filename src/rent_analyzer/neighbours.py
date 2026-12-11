"""Nearby prices: the improved model also looks at what similar listings close by charge.

NeighbourPrice adds two features, the median log price of the k nearest training listings
and of the k nearest with the same room type. It lives inside the model pipeline, so in
cross validation it only ever sees the training folds. When it builds the features for the
training listings themselves, each listing is left out of its own neighbours, so it can
never see its own price.
"""
import numpy as np
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.compose import ColumnTransformer
from sklearn.neighbors import BallTree

from rent_analyzer.preprocess import ALL_FEATURES, build_preprocessor

LOCATION = ["latitude", "longitude"]
NEIGHBOUR_INPUTS = LOCATION + ["room_type"]
MODEL_COLUMNS = ALL_FEATURES + LOCATION


class NeighbourPrice(BaseEstimator, TransformerMixin):
    """Median log price of the k nearest training listings (all, and same room type)."""

    def __init__(self, k=20):
        self.k = k

    def fit(self, X, y):
        self._store(X, y)
        return self

    def fit_transform(self, X, y):
        self._store(X, y)
        return self._features(X, leave_self_out=True)

    def transform(self, X):
        return self._features(X, leave_self_out=False)

    def _store(self, X, y):
        coords = np.radians(X[LOCATION].to_numpy(float))
        self.prices_ = np.asarray(y, float)
        rooms = X["room_type"].to_numpy()
        self.trees_ = {"all": (BallTree(coords, metric="haversine"), np.arange(len(coords)))}
        for room in np.unique(rooms):
            idx = np.flatnonzero(rooms == room)
            self.trees_[room] = (BallTree(coords[idx], metric="haversine"), idx)

    def _median(self, tree, idx, coords, rows, leave_self_out):
        k = min(self.k + int(leave_self_out), len(idx))
        _, near = tree.query(coords, k=k)
        out = np.empty(len(coords))
        for i, found in enumerate(idx[near]):
            if leave_self_out:
                found = found[found != rows[i]][: self.k]
            out[i] = np.median(self.prices_[found])
        return out

    def _features(self, X, leave_self_out):
        coords = np.radians(X[LOCATION].to_numpy(float))
        rows = np.arange(len(X))  # during fit_transform, row i is training listing i
        tree, idx = self.trees_["all"]
        near_all = self._median(tree, idx, coords, rows, leave_self_out)
        near_room = np.empty(len(X))
        rooms = X["room_type"].to_numpy()
        for room in np.unique(rooms):
            mask = rooms == room
            tree, idx = self.trees_.get(room, self.trees_["all"])
            near_room[mask] = self._median(tree, idx, coords[mask], rows[mask], leave_self_out)
        return np.column_stack([near_all, near_room])


class PerGuestNeighbourPrice(NeighbourPrice):
    """The same neighbours, but priced per guest, so a big flat next to a studio still compares fairly."""

    def _store(self, X, y):
        super()._store(X, np.asarray(y, float) - np.log(X["accommodates"].to_numpy(float)))


def build_improved_preprocessor(k=20):
    """The original features, plus the exact location and the nearby prices (overall and per guest)."""
    return ColumnTransformer([
        ("base", build_preprocessor(), ALL_FEATURES),
        ("location", "passthrough", LOCATION),
        ("neighbours", NeighbourPrice(k=k), NEIGHBOUR_INPUTS),
        ("per_guest", PerGuestNeighbourPrice(k=k), NEIGHBOUR_INPUTS + ["accommodates"]),
    ])
