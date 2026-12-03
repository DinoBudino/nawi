"""A handful of SYNTHETIC zones and branches for building the interface.

Deliberately few: the real grid gets its scores from the model (`pipeline/modeling`), so
the demo does not pretend to cover the whole city. Names and figures mirror the concept
prototype and are illustrative only.
"""

from dataclasses import dataclass
from functools import lru_cache

import h3

from nawi.schemas import Driver, ZoneExtras, ZoneRecord

RESOLUTION = 8


@dataclass(frozen=True)
class _Seed:
    name: str
    district: str
    lat: float
    lng: float
    minutes: float
    competitors: int
    p10: int
    p50: int
    p90: int
    served: int
    annual_margin: int
    growth: float
    inclusion: float
    population: int
    businesses: int
    drivers: dict[str, float]


# fmt: off
_SEEDS = (
    _Seed("Wichanzao N-3", "La Esperanza", -8.0655, -79.0435, 8, 1, 150, 190, 240, 44,
          92_000, 0.92, 0.55, 11_800, 420,
          {"population_density": 0.21, "unbanked_businesses": 0.17, "competitor_offices": 0.06,
           "minutes_to_branch": 0.05, "delinquency_rate": -0.04}),
    _Seed("Manuel Arévalo II", "La Esperanza", -8.0525, -79.0560, 11, 1, 130, 170, 225, 39,
          81_000, 0.85, 0.50, 10_400, 360,
          {"population_density": 0.18, "unbanked_businesses": 0.15, "competitor_offices": 0.05,
           "minutes_to_branch": 0.02, "delinquency_rate": -0.05}),
    _Seed("El Porvenir mercado", "El Porvenir", -8.0760, -79.0010, 6, 2, 110, 140, 165, 36,
          70_000, 0.78, 0.48, 9_100, 510,
          {"unbanked_businesses": 0.22, "population_density": 0.10, "minutes_to_branch": 0.07,
           "competitor_offices": -0.03, "delinquency_rate": -0.06}),
    _Seed("Alto Trujillo B-2", "Alto Trujillo", -8.0590, -78.9830, 19, 0, 105, 150, 210, 32,
          64_000, 0.62, 0.95, 8_600, 180,
          {"competitor_offices": 0.19, "population_density": 0.12, "built_up_growth": 0.11,
           "minutes_to_branch": -0.08, "delinquency_rate": -0.04}),
    _Seed("Florencia de Mora 2", "Florencia de Mora", -8.0790, -79.0230, 12, 1, 85, 120, 165, 28,
          51_000, 0.58, 0.80, 7_900, 240,
          {"population_density": 0.13, "competitor_offices": 0.09, "unbanked_businesses": 0.08,
           "delinquency_rate": -0.07, "minutes_to_branch": -0.01}),
    _Seed("Huanchaco El Trópico", "Huanchaco", -8.0465, -79.0760, 22, 0, 80, 120, 180, 23,
          55_000, 0.60, 0.88, 6_300, 150,
          {"built_up_growth": 0.18, "competitor_offices": 0.12, "population_density": 0.06,
           "minutes_to_branch": -0.10, "delinquency_rate": -0.02}),
    _Seed("Jerusalén", "La Esperanza", -8.0740, -79.0400, 10, 2, 90, 115, 140, 30,
          47_000, 0.55, 0.45, 7_200, 270,
          {"population_density": 0.11, "unbanked_businesses": 0.09, "minutes_to_branch": 0.04,
           "competitor_offices": -0.05, "delinquency_rate": -0.03}),
    # Already well served: they show up as evaluated but not profitable.
    _Seed("Centro histórico", "Trujillo", -8.1116, -79.0288, 4, 9, 60, 80, 95, 76,
          -18_000, 0.20, 0.10, 5_400, 890,
          {"competitor_offices": -0.24, "unbanked_businesses": -0.12, "minutes_to_branch": 0.06,
           "population_density": 0.03, "delinquency_rate": -0.02}),
    _Seed("Buenos Aires", "Víctor Larco Herrera", -8.1330, -79.0450, 9, 5, 50, 70, 100, 61,
          -9_000, 0.25, 0.15, 4_900, 310,
          {"competitor_offices": -0.15, "unbanked_businesses": -0.08, "population_density": 0.04,
           "minutes_to_branch": 0.03, "delinquency_rate": -0.01}),
)
# fmt: on

BRANCHES = [
    {
        "name": "Sede Institucional",
        "lat": -8.1121,
        "lng": -79.0280,
        "sede": "Sede 2",
        "is_pilot": True,
    },
    {"name": "Ag. La Esperanza", "lat": -8.0810, "lng": -79.0452, "sede": "Sede 2"},
    {"name": "Ag. El Porvenir", "lat": -8.0853, "lng": -79.0025, "sede": "Sede 1"},
    {"name": "Ag. Óvalo Larco", "lat": -8.1227, "lng": -79.0396, "sede": "Sede 2"},
]


def _record(seed: _Seed) -> ZoneRecord:
    cell = h3.latlng_to_cell(seed.lat, seed.lng, RESOLUTION)
    lat, lng = h3.cell_to_latlng(cell)
    return ZoneRecord(
        h3=cell,
        name=seed.name,
        district=seed.district,
        lat=lat,
        lng=lng,
        minutes_to_branch=seed.minutes,
        competitors=seed.competitors,
        potential_p10=seed.p10,
        potential_p50=seed.p50,
        potential_p90=seed.p90,
        served=seed.served,
        gap=seed.p50 - seed.served,
        annual_margin=seed.annual_margin,
        is_profitable=seed.annual_margin > 0,
        growth_score=seed.growth,
        inclusion_score=seed.inclusion,
    )


@lru_cache
def zone_records() -> tuple[ZoneRecord, ...]:
    return tuple(_record(seed) for seed in _SEEDS)


@lru_cache
def zone_extras() -> dict[str, ZoneExtras]:
    """Card-only fields (population, businesses, drivers) keyed by H3 index."""
    return {
        record.h3: ZoneExtras(
            population=seed.population,
            businesses=seed.businesses,
            drivers=[Driver(feature=f, contribution=c) for f, c in seed.drivers.items()],
        )
        for seed, record in zip(_SEEDS, zone_records(), strict=True)
    }
