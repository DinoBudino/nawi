"""Modeling functions on small hand-made data (no downloads, no database)."""

import numpy as np
import pandas as pd
import pytest
from openpyxl import Workbook

from nawi.modeling.districts import match_offices
from nawi.modeling.finance import UnitEconomics, zone_net_rate
from nawi.modeling.potential import province_table, train
from nawi.modeling.scoring import ACCESS_HALF_KM, financial_access, name_cells, served_soles
from nawi.pipeline.sources.sbs import read_offices


def _sbs_sheet(path):
    """Same layout as the SBS "por oficina" tables: merged blocks, two header rows."""
    wb = Workbook()
    ws = wb.active
    ws.append(["Créditos Directos y Depósitos por Oficina"])
    ws.append(["31/10/2026"])
    ws.append(["(En miles de soles)"])
    ws.append([])
    ws.append(
        [
            "Empresa",
            "Ubicación",
            None,
            None,
            "Código de oficina",
            "Total Depósitos",
            "Créditos Directos",
            None,
            None,
        ]
    )
    ws.append([None, "Departamento", "Provincia", "Distrito", None, None, "MN", "ME", "Total"])
    ws.append([])
    ws.append(["CMAC TRUJILLO", "La Libertad", "Trujillo", "Trujillo", 6, 100.0, 90, 10, 100.0])
    ws.append([None, None, None, None, 8, 50.0, 40, 0, 40.0])  # merged district cell
    ws.append([None, None, None, "Laredo", 72, 5.0, 20, 0, 20.0])
    ws.append(["TOTAL", None, None, None, None, 155.0, None, None, 160.0])
    wb.save(path)


def test_read_offices_fills_merged_cells_and_skips_totals(tmp_path):
    path = tmp_path / "C-1234-oc2026.xlsx"
    _sbs_sheet(path)
    offices = read_offices(path, "municipal")
    assert offices["district"].tolist() == ["Trujillo", "Trujillo", "Laredo"]
    assert offices["loans_k"].tolist() == [100.0, 40.0, 20.0]
    assert offices["company"].eq("CMAC TRUJILLO").all()
    assert offices["is_microfinance"].all()


DISTRICTS = pd.DataFrame(
    {
        "ubigeo": ["130101", "130106", "110301", "070101"],
        "department": ["LA LIBERTAD", "LA LIBERTAD", "ICA", "CALLAO"],
        "province": ["TRUJILLO", "TRUJILLO", "NASCA", "CALLAO"],
        "district": ["TRUJILLO", "LAREDO", "NASCA", "CALLAO"],
    }
)


def test_match_offices_handles_aliases_and_spelling():
    offices = pd.DataFrame(
        {
            "department": ["La Libertad", "Ica", "Callao", "Lima"],
            "province": ["Trujillo", "Nazca", "Prov. Const. del Callao", "Lima"],
            "district": ["Trujillo", "Nasca", "Callao", "Miraflores"],
        }
    )
    ubigeos = match_offices(offices, DISTRICTS)["ubigeo"]
    assert ubigeos.iloc[:3].tolist() == ["130101", "110301", "070101"]
    assert pd.isna(ubigeos.iloc[3])  # unknown district stays unmatched


def _synthetic_provinces(n=80, seed=0):
    rng = np.random.default_rng(seed)
    rows = []
    for i in range(n):
        income = rng.uniform(300, 1200)
        density = rng.uniform(1, 9)
        rows.append(
            {
                "ubigeo": f"{i:06d}",
                "department": f"D{i % 10}",
                "province": f"P{i}",
                "district": f"P{i}",
                "population": 50_000,
                "area_km2": 50_000 / np.exp(density),
                "income_per_capita": income,
                "years_of_education": rng.uniform(4, 12),
                "active_taxpayers": rng.uniform(100, 3000),
                "micro_loans_k": max(
                    0.0, (income * 2 + density * 200) * 50 * rng.uniform(0.3, 1.0)
                ),
                "micro_offices": 1,
            }
        )
    return pd.DataFrame(rows)


def test_model_learns_demand_and_orders_its_range():
    districts = _synthetic_provinces()
    table = districts.assign(
        log_population_density=np.log1p(districts.population / districts.area_km2)
    )
    provinces = province_table(table.assign(taxpayers_per_1000=0))
    model = train(provinces)
    assert model.metrics["pinball_reachable"] <= model.metrics["pinball_baseline"] * 1.05
    pred = model.predict(provinces)
    assert (pred["potential_p10"] <= pred["potential_p50"]).all()
    assert (pred["potential_p50"] <= pred["potential_p90"]).all()
    rich = provinces.loc[[provinces["income_per_capita"].idxmax()]]
    poor = provinces.loc[[provinces["income_per_capita"].idxmin()]]
    assert (
        model.predict(rich)["potential_p50"].iloc[0] > model.predict(poor)["potential_p50"].iloc[0]
    )


def test_served_keeps_the_province_rate_and_favours_access():
    cells = pd.DataFrame({"population": [1000, 1000], "financial_access": [0.9, 0.1]})
    served = served_soles(cells, micro_loans_per_capita=1500)
    assert served.sum() == pytest.approx(1500 * 2000)
    assert served.iloc[0] > served.iloc[1]


def test_access_uses_several_points_so_one_new_point_moves_it_little():
    far = np.array([[2.0, 2.5, 3.0, 3.5, 4.0, 6.0]])
    with_new_atm = np.array([[0.1, 2.0, 2.5, 3.0, 3.5, 4.0]])
    before, after = financial_access(far)[0], financial_access(with_new_atm)[0]
    assert 0 < before < after < 1

    def nearest_only(d):
        return 1 / (1 + (d.min() / ACCESS_HALF_KM) ** 2)

    # Nearest point only: the new ATM almost triples the access. Five points: well under 2x.
    assert nearest_only(with_new_atm) / nearest_only(far) > 2.5
    assert after / before < 2


def test_names_use_nearest_place_and_number_repeats():
    cells = pd.DataFrame(
        {
            "lat": [-8.080, -8.081, -8.300],
            "lng": [-79.040, -79.041, -79.300],
            "district": ["LA ESPERANZA", "LA ESPERANZA", "SIMBAL"],
            "population": [500, 900, 50],
        }
    )
    places = pd.DataFrame(
        {"name": ["Wichanzao"], "category": ["neighbourhood"], "lat": [-8.0805], "lng": [-79.0405]}
    )
    assert name_cells(cells, places).tolist() == ["Wichanzao 2", "Wichanzao 1", "Simbal"]


def test_zone_net_rate_drops_with_distance_and_lower_income():
    econ = UnitEconomics("2026-10", 1e9, 100_000, 0.20, 0.04, 0.10, 0.03)
    assert econ.ticket == 10_000
    assert econ.net_rate == pytest.approx(0.03)
    near = zone_net_rate(econ, pd.Series([900.0]), pd.Series([5.0]), reference_income=900)
    far = zone_net_rate(econ, pd.Series([900.0]), pd.Series([60.0]), reference_income=900)
    poor = zone_net_rate(econ, pd.Series([450.0]), pd.Series([5.0]), reference_income=900)
    assert near.iloc[0] > far.iloc[0]
    assert near.iloc[0] > poor.iloc[0]
