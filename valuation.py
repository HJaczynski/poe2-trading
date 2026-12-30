"""Joint quantile model for asking prices in hundredths of a Divine."""

import numpy as np
from catboost import CatBoostRegressor
from sklearn.feature_extraction import DictVectorizer

from feature_engineering import features
from similarity import Comparables

LEVELS = [0.1, 0.25, 0.5, 0.75, 0.9]


class AskingModel:
    def __init__(self, rows):
        self.rows = rows
        self.encoder = DictVectorizer(sparse=False)
        x = self.encoder.fit_transform(map(features, rows))
        prices = [r["price"] for r in rows]
        self.comps = Comparables(x, prices)
        self.model = CatBoostRegressor(
            loss_function="MultiQuantile:alpha=0.1,0.25,0.5,0.75,0.9",
            iterations=220,
            depth=5,
            learning_rate=0.07,
            random_seed=42,
            thread_count=2,
            verbose=False,
            allow_writing_files=False,
        ).fit(x, prices)

    def predict(self, rows):
        attrs = list(map(features, rows))
        x = self.encoder.transform(attrs)
        values = np.sort(self.model.predict(x), axis=1).round().astype(int)
        for f, q, (med, distance, ids) in zip(attrs, values, self.comps.lookup(x)):
            yield dict(
                quantiles=q.tolist(),
                comparable=med,
                distance=distance,
                unseen=sorted(set(f) - self.encoder.vocabulary_.keys()),
                neighbors=[self.rows[i]["id"] for i in ids],
            )
