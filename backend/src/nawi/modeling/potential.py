"""Demand model: reachable micro and small business credit per inhabitant, across provinces.

Why provinces: the SBS books loans at the office that granted them. At district level 80 %
of districts show zero because their residents borrow at offices in a neighbouring
district; a province (city plus surroundings) mostly contains its own borrowers.

What it predicts, per inhabitant:
- `potential_p50`: the **reachable** level, the 75th percentile of credit per inhabitant
  among provinces with similar demand (quantile gradient boosting with monotone
  constraints). Below it there is room to grow.
- `potential_p10` / `potential_p90`: how certain that estimate is: the 10th and 90th
  percentiles of the reachable level over models refitted on bootstrap samples of
  provinces. Wide where few provinces resemble the zone.

MAPIE (conformalized quantile regression) validates the model: the share of held-out
provinces inside its 80 % interval is stored with each run. That interval describes how
much credit varies between similar provinces, which is far wider than the uncertainty of
the reachable level itself, so it is not used as the per-zone range.

Only demand variables go in (density, income, education, formal businesses); the number of
offices is left out so the model does not learn that "credit is where offices are".

Why this model (spatial CV over 196 provinces, see `cross_validate`): a monotone
HistGradientBoosting had the lowest pinball loss (401.7, vs 415.6 for an unconstrained
LightGBM and 413.4 for a linear quantile regression; baseline 537.4). Monotone constraints
guarantee that more density, income, education or formal businesses never lower the
reachable level, which makes each zone's explanation defensible. A linear model scored
about the same but extrapolates without bound on dense urban cells (17-22 % of Trujillo's
cells lie outside the provinces' range): up to S/ 25,589 per inhabitant, four times the
highest province. Trees stay within the observed range.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd
from mapie.regression import ConformalizedQuantileRegressor
from scipy.stats import spearmanr
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.model_selection import GroupKFold, GroupShuffleSplit

FEATURES = [
    "log_population_density",
    "income_per_capita",
    "years_of_education",
    "taxpayers_per_1000",
]
TARGET = "micro_loans_per_capita"
REACHABLE_QUANTILE = 0.75
CONFIDENCE = 0.8  # p10-p90 range
SEED = 7

# Small data (~200 provinces): shallow trees, strong regularisation.
MODEL_PARAMS: dict[str, Any] = {
    "max_iter": 300,
    "learning_rate": 0.03,
    "max_leaf_nodes": 7,
    "max_depth": 3,
    "min_samples_leaf": 12,
    "l2_regularization": 1.0,
    # +1: the reachable level never decreases as the feature grows (same order as FEATURES).
    "monotonic_cst": [1, 1, 1, 1],
    "random_state": SEED,
}


def province_table(districts: pd.DataFrame) -> pd.DataFrame:
    """Aggregate the district table to provinces (population-weighted intensive features)."""

    def weighted(column: str):
        return lambda s: float(np.average(s, weights=districts.loc[s.index, "population"]))

    grouped = districts.groupby(["department", "province"])
    table = grouped.agg(
        population=("population", "sum"),
        micro_loans_k=("micro_loans_k", "sum"),
        micro_offices=("micro_offices", "sum"),
        active_taxpayers=("active_taxpayers", "sum"),
        log_population_density=("log_population_density", weighted("log_population_density")),
        income_per_capita=("income_per_capita", weighted("income_per_capita")),
        years_of_education=("years_of_education", weighted("years_of_education")),
    ).reset_index()
    table["taxpayers_per_1000"] = table["active_taxpayers"] * 1000 / table["population"]
    table[TARGET] = table["micro_loans_k"] * 1000 / table["population"]
    return table


def _quantile_model(alpha: float) -> HistGradientBoostingRegressor:
    return HistGradientBoostingRegressor(loss="quantile", quantile=alpha, **MODEL_PARAMS)


def pinball(y: np.ndarray, pred: np.ndarray, alpha: float) -> float:
    diff = y - pred
    return float(np.mean(np.maximum(alpha * diff, (alpha - 1) * diff)))


BOOTSTRAP_MODELS = 40


@dataclass
class PotentialModel:
    reachable: HistGradientBoostingRegressor
    interval: ConformalizedQuantileRegressor
    bootstrap: list[HistGradientBoostingRegressor] = field(default_factory=list)
    features: list[str] = field(default_factory=lambda: list(FEATURES))
    metrics: dict[str, Any] = field(default_factory=dict)

    def predict(self, X: pd.DataFrame) -> pd.DataFrame:
        """Credit per inhabitant (soles): p10, p50 (reachable) and p90, with p10 ≤ p50 ≤ p90."""
        X = X[self.features]
        p50 = np.clip(self.reachable.predict(X), 0, None)
        draws = np.clip(np.column_stack([m.predict(X) for m in self.bootstrap]), 0, None)
        low, high = np.percentile(draws, 10, axis=1), np.percentile(draws, 90, axis=1)
        return pd.DataFrame(
            {
                "potential_p10": np.minimum(low, p50),
                "potential_p50": p50,
                "potential_p90": np.maximum(high, p50),
            },
            index=X.index,
        )


def cross_validate(
    table: pd.DataFrame, n_splits: int = 5, make: Callable[[float], Any] | None = None
) -> dict[str, float]:
    """Spatial cross-validation: whole departments are held out in each fold. `make(alpha)`
    builds the quantile model to evaluate (default: the production model)."""
    make = make or _quantile_model
    X, y, groups = table[FEATURES], table[TARGET].to_numpy(), table["department"]
    reachable, median = np.zeros(len(y)), np.zeros(len(y))
    for train, test in GroupKFold(n_splits=n_splits).split(X, y, groups):
        reachable[test] = (
            make(REACHABLE_QUANTILE).fit(X.iloc[train], y[train]).predict(X.iloc[test])
        )
        median[test] = make(0.5).fit(X.iloc[train], y[train]).predict(X.iloc[test])
    # Baseline: the same quantile of the training data, ignoring every feature.
    baseline = np.full(len(y), np.quantile(y, REACHABLE_QUANTILE))
    return {
        "folds": n_splits,
        "pinball_reachable": round(pinball(y, reachable, REACHABLE_QUANTILE), 1),
        "pinball_baseline": round(pinball(y, baseline, REACHABLE_QUANTILE), 1),
        "share_below_reachable": round(float(np.mean(y <= reachable)), 3),
        "spearman_median": round(float(spearmanr(median, y).statistic), 3),
        "mae_median": round(float(np.mean(np.abs(median - y))), 1),
    }


def train(table: pd.DataFrame, conformalize_share: float = 0.3) -> PotentialModel:
    """Fit the reachable-level model and the conformal interval; record CV metrics."""
    X, y, groups = table[FEATURES], table[TARGET].to_numpy(), table["department"]
    metrics = cross_validate(table)

    split = GroupShuffleSplit(n_splits=1, test_size=conformalize_share, random_state=SEED)
    fit_idx, cal_idx = next(split.split(X, y, groups))
    lo, hi = (1 - CONFIDENCE) / 2, (1 + CONFIDENCE) / 2
    quantile_models = [_quantile_model(q).fit(X.iloc[fit_idx], y[fit_idx]) for q in (lo, hi, 0.5)]
    interval = ConformalizedQuantileRegressor(
        quantile_models, confidence_level=CONFIDENCE, prefit=True
    ).conformalize(X.iloc[cal_idx], y[cal_idx])
    _, bounds = interval.predict_interval(X.iloc[cal_idx])
    inside = (y[cal_idx] >= bounds[:, 0, 0]) & (y[cal_idx] <= bounds[:, 1, 0])
    metrics["interval_coverage_calibration"] = round(float(np.mean(inside)), 3)

    reachable = _quantile_model(REACHABLE_QUANTILE).fit(X, y)
    rng = np.random.default_rng(SEED)
    bootstrap = []
    for _ in range(BOOTSTRAP_MODELS):
        rows = rng.integers(0, len(y), len(y))
        bootstrap.append(_quantile_model(REACHABLE_QUANTILE).fit(X.iloc[rows], y[rows]))
    metrics |= {
        "rows": len(table),
        "reachable_quantile": REACHABLE_QUANTILE,
        "confidence_level": CONFIDENCE,
        "bootstrap_models": BOOTSTRAP_MODELS,
    }
    return PotentialModel(
        reachable=reachable, interval=interval, bootstrap=bootstrap, metrics=metrics
    )
