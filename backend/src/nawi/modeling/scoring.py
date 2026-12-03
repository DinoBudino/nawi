"""From features per cell to what the app shows: potential, gap, margin, scores, drivers.

Units: the demand model predicts soles of microfinance credit per inhabitant. Customers are
soles divided by Caja Trujillo's average loan per borrower (SBS), so "potential customers"
means borrowers at Caja Trujillo's average ticket.

Served today: the province's real microfinance loans (SBS, all lenders) per inhabitant,
spread over cells by population and closeness to the 5 nearest financial points (people near offices
borrow more). It is an estimate of the system, not Caja Trujillo's own portfolio, which is
not public.
"""

import numpy as np
import pandas as pd
import shap

from nawi.modeling.finance import UnitEconomics, zone_net_rate
from nawi.modeling.potential import FEATURES, PotentialModel

# Model feature → key shown in the app (schemas.DriverFeature).
DRIVER_KEYS = {
    "log_population_density": "population_density",
    "income_per_capita": "income_per_capita",
    "years_of_education": "years_of_education",
    "taxpayers_per_1000": "formal_businesses",
}
ACCESS_HALF_KM = 1.5  # a financial point's pull on borrowing halves at this distance
# Served credit follows the 5 nearest financial points, not only the nearest: OSM is sparse
# and edited daily, and with one point a single new ATM swung a zone's gap by more than half
# (see docs/model-card.md, "Sensibilidad a OpenStreetMap").
ACCESS_POINTS = 5
PLACE_RADIUS_KM = 1.5
PLACE_KINDS = {"neighbourhood", "suburb", "quarter", "village", "hamlet", "town", "city_block"}


def _rank(series: pd.Series) -> pd.Series:
    return series.rank(pct=True, method="average").fillna(0)


def financial_access(distances_km: np.ndarray) -> np.ndarray:
    """Closeness of each cell (row) to the financial system, from its distances to every
    financial point (columns): the average pull of its ACCESS_POINTS nearest points, 0 to 1."""
    nearest = np.sort(distances_km, axis=1)[:, :ACCESS_POINTS]
    return (1 / (1 + (nearest / ACCESS_HALF_KM) ** 2)).mean(axis=1)


def served_soles(cells: pd.DataFrame, micro_loans_per_capita: float) -> pd.Series:
    """Microfinance credit already granted in each cell (soles), from the province total."""
    access = cells["financial_access"]
    weight = access / np.average(access, weights=cells["population"])
    return micro_loans_per_capita * cells["population"] * weight


def drivers(model: PotentialModel, cells: pd.DataFrame) -> list[dict[str, float]]:
    """SHAP contribution of each feature to the cell's reachable credit, as shares of the
    total absolute contribution (so cards compare zones on the same scale)."""
    explainer = shap.TreeExplainer(model.reachable)
    values = explainer.shap_values(cells[FEATURES])
    out = []
    for row in values:
        total = np.abs(row).sum() or 1.0
        out.append(
            {DRIVER_KEYS[f]: round(float(v / total), 3) for f, v in zip(FEATURES, row, strict=True)}
        )
    return out


def name_cells(cells: pd.DataFrame, places: pd.DataFrame) -> pd.Series:
    """Nearest neighbourhood name within 1.5 km, else the district; repeats get a number."""
    places = places[places["category"].isin(PLACE_KINDS) & places["name"].str.len().gt(0)]
    lat0 = np.radians(cells["lat"].to_numpy())[:, None]
    dlat = np.radians(places["lat"].to_numpy()[None, :]) - lat0
    dlng = (
        np.radians(places["lng"].to_numpy()[None, :]) - np.radians(cells["lng"].to_numpy())[:, None]
    )
    km = 6371 * np.sqrt(dlat**2 + (np.cos(lat0) * dlng) ** 2)
    nearest = km.argmin(axis=1)
    names = np.where(
        km.min(axis=1) <= PLACE_RADIUS_KM,
        places["name"].to_numpy()[nearest],
        cells["district"].str.title().to_numpy(),
    )
    names = pd.Series(names, index=cells.index)
    order = cells["population"].rank(ascending=False, method="first")
    rank_in_name = order.groupby(names).rank(method="first").astype(int)
    repeated = names.map(names.value_counts()) > 1
    return names.where(~repeated, names + " " + rank_in_name.astype(str))


def score_cells(
    cells: pd.DataFrame,
    model: PotentialModel,
    econ: UnitEconomics,
    micro_loans_per_capita: float,
    places: pd.DataFrame,
) -> pd.DataFrame:
    """One prediction row per cell, with the fields of `analytics.predictions`."""
    rates = model.predict(cells)
    ticket = econ.ticket
    out = pd.DataFrame(index=cells.index)
    out["h3"] = cells["h3"]
    for q in ("p10", "p50", "p90"):
        out[f"potential_{q}"] = (rates[f"potential_{q}"] * cells["population"] / ticket).round()
    served = served_soles(cells, micro_loans_per_capita) / ticket
    out["served"] = served.round().astype(int)
    out["gap"] = (out["potential_p50"] - out["served"]).clip(lower=0).round()

    net = zone_net_rate(
        econ,
        income=cells["income_per_capita"],
        minutes=cells["minutes_to_branch"],
        reference_income=float(np.average(cells["income_per_capita"], weights=cells["population"])),
    )
    out["net_rate"] = net
    out["annual_margin"] = (out["gap"] * ticket * net).round()
    out["is_profitable"] = out["annual_margin"] > 0

    # Growth: how much profitable business the zone offers. Inclusion: where credit is
    # scarce (low penetration, far from financial points, lower income).
    out["growth_score"] = _rank(out["annual_margin"].clip(lower=0)).round(3)
    penetration = out["served"] / out["potential_p50"].replace(0, np.nan)
    out["inclusion_score"] = (
        (
            _rank(-penetration.fillna(0))
            + _rank(cells["financial_km"])
            + _rank(-cells["income_per_capita"])
        )
        / 3
    ).round(3)
    out["shap"] = drivers(model, cells)
    out["name"] = name_cells(cells, places)
    return out
