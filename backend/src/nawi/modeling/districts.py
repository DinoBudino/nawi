"""National table: one row per district with demand variables and microfinance loans.

The demand model learns, across all districts of Peru, how much microfinance credit per
inhabitant districts with similar demand reach. Inputs only describe demand (people,
income, businesses); the number of offices is left out on purpose, otherwise the model
would learn that "there is credit where there are offices".
"""

import re

import numpy as np
import pandas as pd

from nawi.pipeline.sources.sbs import district_key
from nawi.text import normalize

# SBS spellings that differ from the INEI names (after accents/case/punctuation removal).
PROVINCE_ALIASES = {"provconstdelcallao": "callao", "nazca": "nasca"}

# Features of the demand model, computed the same way for districts and for H3 cells.
DEMAND_FEATURES = [
    "log_population_density",
    "income_per_capita",
    "years_of_education",
    "taxpayers_per_1000",
    "log_population",
]
TARGET = "micro_loans_per_capita"  # soles of micro + small business loans per inhabitant


def _compact(text: str) -> str:
    text = re.sub(r"\(.*?\)", "", str(text))  # "Pueblo Libre (Magdalena Vieja)"
    return "".join(ch for ch in normalize(text) if ch.isalnum())


def match_offices(offices: pd.DataFrame, districts: pd.DataFrame) -> pd.DataFrame:
    """Add `ubigeo` to each SBS office by name: exact key, then prefix within its province."""
    d = districts[["ubigeo", "department", "province", "district"]].copy()
    d["dep"] = d["department"].map(_compact)
    d["prov"] = d["province"].map(_compact)
    d["dist"] = d["district"].map(_compact)
    exact = {
        district_key(a, b, c): u
        for a, b, c, u in zip(d.department, d.province, d.district, d.ubigeo, strict=True)
    }
    by_province: dict[tuple[str, str], list[tuple[str, str]]] = {}
    for row in d.itertuples():
        by_province.setdefault((row.dep, row.prov), []).append((row.dist, row.ubigeo))

    def find(dep: str, prov: str, dist: str) -> str | None:
        if (hit := exact.get(district_key(dep, prov, dist))) is not None:
            return hit
        dep_c, dist_c = _compact(dep), _compact(dist)
        prov_c = PROVINCE_ALIASES.get(_compact(prov), _compact(prov))
        candidates = by_province.get((dep_c, prov_c), [])
        if not dist_c:
            return None
        hits = [u for name, u in candidates if name == dist_c] or [
            u for name, u in candidates if name.startswith(dist_c) or dist_c.startswith(name)
        ]
        return hits[0] if len(hits) == 1 else None

    out = offices.copy()
    out["ubigeo"] = [
        find(a, b, c) for a, b, c in zip(out.department, out.province, out.district, strict=True)
    ]
    return out


def build_district_table(
    districts: pd.DataFrame, offices: pd.DataFrame, taxpayers: pd.DataFrame
) -> pd.DataFrame:
    """Demand variables and microfinance loans per district (districts with population)."""
    matched = match_offices(offices, districts)
    # Target: micro and small business loans (all lenders; banks by their share, see sbs.py).
    lent = matched[matched["ubigeo"].notna() & (matched["small_business_loans_k"] > 0)]
    loans = lent.groupby("ubigeo").agg(
        micro_loans_k=("small_business_loans_k", "sum"),
        micro_offices=("small_business_loans_k", "size"),
    )
    table = (
        pd.DataFrame(districts.drop(columns="geometry", errors="ignore"))
        .merge(loans, on="ubigeo", how="left")
        .merge(taxpayers[["ubigeo", "active_taxpayers"]], on="ubigeo", how="left")
    )
    table[["micro_loans_k", "micro_offices", "active_taxpayers"]] = table[
        ["micro_loans_k", "micro_offices", "active_taxpayers"]
    ].fillna(0)
    table = table[table["population"] > 0].copy()  # new districts have no estimate yet
    add_demand_features(table)
    table[TARGET] = table["micro_loans_k"] * 1000 / table["population"]
    return table.reset_index(drop=True)


def add_demand_features(df: pd.DataFrame) -> pd.DataFrame:
    """Derived features. Needs population, area_km2 and active_taxpayers columns."""
    area = df["area_km2"].clip(lower=0.05)
    df["log_population_density"] = np.log1p(df["population"] / area)
    df["log_population"] = np.log1p(df["population"])
    df["taxpayers_per_1000"] = df["active_taxpayers"] * 1000 / df["population"].clip(lower=1)
    return df
