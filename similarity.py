"""Distance in standardized item attributes, within a single cohort."""

from statistics import median

from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import StandardScaler


class Comparables:
    def __init__(self, x, prices):
        self.scaler = StandardScaler()
        self.index = NearestNeighbors(
            n_neighbors=min(50, len(prices)), algorithm="kd_tree"
        ).fit(self.scaler.fit_transform(x))
        self.prices = prices

    def lookup(self, x):
        distances, indices = self.index.kneighbors(self.scaler.transform(x))
        return [
            (int(median(self.prices[i] for i in ids)), float(ds[0]), ids.tolist())
            for ids, ds in zip(indices, distances)
        ]
