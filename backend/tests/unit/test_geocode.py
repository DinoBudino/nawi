"""Address matching with OSM and the locks around Google Geocoding."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from nawi.geocode import google
from nawi.geocode.addresses import (
    add_manual_zones,
    build_index,
    business_key,
    fuzzy_doors,
    infer_zones,
    infer_zones_from_landmarks,
    landmark_points,
    locate,
    name_frequency,
    same_business,
    street_key,
    zone_key,
)

# ── normalisation ───────────────────────────────────────────────────────────


def test_street_names_match_across_sources():
    assert street_key("Avenida Gral. Teodoro Valcárcel") == street_key("TEODORO VALCARCEL")
    assert street_key("Jirón Francisco Pizarro") == "francisco pizarro"
    assert street_key("Calle Sta. Rosa") == "santa rosa"


def test_zone_names_match_across_sources():
    assert zone_key("Urbanización San Isidro 2ª Etapa") == zone_key("SAN ISIDRO ET. 2")
    assert zone_key("EL RECREO 2DA ETAPA") == "el recreo 2"
    assert zone_key("SAN ANDRES II ETAPA") == "san andres 2"
    assert zone_key("Asentamiento Humano San Luis") == "san luis"
    assert zone_key("C.V. COVICORTI ET. 5") == "covicorti 5"
    assert zone_key("CPME. ALTO TRUJILLO") == "alto trujillo"
    assert zone_key("CENTRO") == "centro"
    assert zone_key("SAN JUAN V") == "san juan 5"  # a stage, not a prefix


def test_business_key_drops_legal_suffixes():
    assert business_key("LA MIA NONNA PIZZERIA S.A.C.") == "la mia nonna pizzeria"
    assert business_key("IMPULSE TELECOM S.A.C. - IMPULSE") == "impulse"


# ── locating on a tiny made-up town ─────────────────────────────────────────
# One district (a square), two crossing streets, one shop and one urbanización.
SQUARE = [[-79.04, -8.13], [-79.00, -8.13], [-79.00, -8.09], [-79.04, -8.09], [-79.04, -8.13]]
DISTRICTS = {
    "features": [
        {
            "properties": {"ubigeo": "130101"},
            "geometry": {"type": "Polygon", "coordinates": [SQUARE]},
        }
    ]
}


def _way(name, coords):
    return {"tags": {"name": name}, "geometry": [{"lon": x, "lat": y} for x, y in coords]}


STREETS = {
    "elements": [
        _way("Avenida Larga", [(-79.035, -8.11), (-79.005, -8.11)]),  # ~3.3 km
        _way("Calle Corta", [(-79.02, -8.105), (-79.02, -8.115)]),  # ~1.1 km
        _way("Calle Otra", [(-79.03, -8.10), (-79.03, -8.12)]),
    ]
}
AREAS = {"elements": [{"lat": -8.112, "lon": -79.012, "tags": {"name": "Urbanización El Sol"}}]}
SHOPS = {"elements": [{"lat": -8.1101, "lon": -79.0121, "tags": {"name": "Panadería Mi Pan"}}]}


@pytest.fixture
def index():
    return build_index(DISTRICTS, STREETS, AREAS, SHOPS)


def test_street_and_zone(index):
    found = locate(index, "130101", street_key("LARGA"), zone_key("URB. EL SOL"))
    assert found.level == "calle_urbanizacion"
    assert found.lat == pytest.approx(-8.11, abs=1e-4)
    assert found.lng == pytest.approx(-79.012, abs=1e-3)


def test_short_street_alone_uses_its_middle(index):
    found = locate(index, "130101", street_key("CORTA"), "")
    assert found.level == "calle"
    assert found.lat == pytest.approx(-8.11, abs=1e-3)


def test_long_street_alone_is_not_guessed(index):
    index.default_zones.clear()
    assert locate(index, "130101", street_key("LARGA"), "").level == "sin_ubicar"


def test_long_street_without_zone_uses_the_stretch_by_the_centre(index):
    found = locate(index, "130101", street_key("LARGA"), "")  # Trujillo: Plaza de Armas
    assert found.level == "calle"
    assert found.lng == pytest.approx(-79.0299, abs=1e-3)


def test_zone_only_and_nothing(index):
    assert locate(index, "130101", "", zone_key("EL SOL")).level == "urbanizacion"
    assert locate(index, "130101", "calle inexistente", "").level == "sin_ubicar"


def test_shop_with_same_name_nearby_is_the_door(index):
    found = locate(
        index, "130101", street_key("LARGA"), zone_key("EL SOL"), "MI PAN S.A.C. - PANADERIA MI PAN"
    )
    assert found.level == "puerta_osm"


def test_a_brand_in_a_longer_name_is_the_same_business():
    frequency = name_frequency(["grupo otiplast", "proteina real", "torres"] + ["torres"] * 9)
    assert same_business(business_key("GRUPO OTIPLAST E.I.R.L."), "otiplast", frequency)
    assert same_business(business_key("PROTEINA REAL SAC"), "proteino real", frequency)  # typo


def test_surnames_and_generic_words_are_not_enough():
    frequency = name_frequency(["inversiones g torres"] + ["torres"] * 9 + ["instituto"] * 9)
    assert not same_business(business_key("INVERSIONES G & TORRES"), "ferreteria torres", frequency)
    assert not same_business(business_key("INSTITUTO SUPERIOR P"), "instituto superior", frequency)


def _shop_index(*shops):
    elements = [{"lat": lat, "lon": lng, "tags": {"name": n}} for n, lng, lat in shops]
    return build_index(DISTRICTS, STREETS, AREAS, {"elements": elements})


def test_fuzzy_door_moves_a_business_to_the_shop_nearby():
    index = _shop_index(("Otiplast", -79.0121, -8.1101))
    doors = fuzzy_doors(index, [("grupo otiplast", -79.012, -8.112)])  # ~220 m away
    assert list(doors) == [0]
    assert fuzzy_doors(index, [("grupo otiplast", -79.03, -8.12)]) == {}  # 2 km: too far


def test_a_shop_claimed_by_two_businesses_is_left_alone():
    index = _shop_index(("Otiplast", -79.0121, -8.1101))
    rows = [("grupo otiplast", -79.012, -8.112), ("otiplast import", -79.0122, -8.111)]
    assert fuzzy_doors(index, rows) == {}


def test_zone_inferred_where_its_streets_meet(index):
    added = infer_zones(index, {("130101", "las flores"): {"corta", "larga"}})
    assert added == 1
    found = locate(index, "130101", "", "las flores")
    assert found.level == "urbanizacion"
    assert found.lng == pytest.approx(-79.02, abs=1e-3)  # the crossing


def test_zone_kept_under_an_old_ubigeo_is_found_next_door():
    # SUNAT still writes Alto Trujillo businesses with El Porvenir's ubigeo.
    east = [[-79.00, -8.13], [-78.96, -8.13], [-78.96, -8.09], [-79.00, -8.09], [-79.00, -8.13]]
    far = [[-78.90, -8.13], [-78.86, -8.13], [-78.86, -8.09], [-78.90, -8.09], [-78.90, -8.13]]
    districts = {
        "features": [
            *DISTRICTS["features"],
            {
                "properties": {"ubigeo": "130112"},
                "geometry": {"type": "Polygon", "coordinates": [east]},
            },
            {
                "properties": {"ubigeo": "130199"},
                "geometry": {"type": "Polygon", "coordinates": [far]},
            },
        ]
    }
    areas = {"elements": [{"lat": -8.11, "lon": -78.99, "tags": {"name": "Alto Trujillo"}}]}
    index = build_index(districts, STREETS, areas, SHOPS)
    assert locate(index, "130101", "", zone_key("C.P. ALTO TRUJILLO")).level == "urbanizacion"
    assert locate(index, "130199", "", zone_key("ALTO TRUJILLO")).level == "sin_ubicar"  # 9 km


def _landmark(name, lng, lat):
    return {"lat": lat, "lon": lng, "tags": {"name": name}}


def test_zone_placed_by_landmarks_named_after_it(index):
    landmarks = landmark_points(
        {
            "elements": [
                _landmark("Institución Educativa Ingeniería", -79.03, -8.12),
                _landmark("I.E. Inicial Ingeniería", -79.0302, -8.1201),
                _landmark("Mercado Los Pinos", -79.035, -8.095),
                _landmark("Parque Los Pinos", -79.005, -8.125),  # 4 km away: ambiguous
                _landmark("Parque Víctor Raúl Haya de la Torre", -79.01, -8.10),
            ]
        }
    )
    keys = [
        ("130101", zone_key(z)) for z in ("INGENIERIA II", "LOS PINOS", "VICTOR RAUL HAYA DE LA TO")
    ]
    assert infer_zones_from_landmarks(index, keys, landmarks) == 2
    assert locate(index, "130101", "", zone_key("INGENIERIA II")).lng == pytest.approx(
        -79.03, abs=1e-3
    )
    assert locate(index, "130101", "", zone_key("LOS PINOS")).level == "sin_ubicar"
    assert (
        locate(index, "130101", "", zone_key("VICTOR RAUL HAYA DE LA TO")).level == "urbanizacion"
    )


def test_street_written_by_surname_only(index):
    streets = {
        "elements": [
            *STREETS["elements"],
            _way("Jirón Luis José de Orbegoso", [(-79.025, -8.10), (-79.025, -8.104)]),
        ]
    }
    town = build_index(DISTRICTS, streets, AREAS, SHOPS)
    assert town.street("130101", street_key("ORBEGOSO"))
    assert not town.street("130101", street_key("ORBEGOSO"), by_surname=False)
    assert not town.street("130101", street_key("JOSE"))  # not the end of the name


def test_zone_with_a_typo_but_not_a_cut_or_another_stage():
    areas = {
        "elements": [
            {"lat": -8.11, "lon": -79.03, "tags": {"name": "Urbanización Vista Alegre"}},
            {"lat": -8.12, "lon": -79.02, "tags": {"name": "Las Palmeras"}},
            {"lat": -8.10, "lon": -79.01, "tags": {"name": "El Milagro Etapa 8"}},
        ]
    }
    town = build_index(DISTRICTS, STREETS, areas, SHOPS)
    assert locate(town, "130101", "", zone_key("VISTA LEGRE")).level == "urbanizacion"
    assert locate(town, "130101", "", zone_key("LAS PALMERAS DE")).level == "sin_ubicar"
    assert locate(town, "130101", "", zone_key("LAS PALMERAS DE M")).level == "sin_ubicar"
    assert locate(town, "130101", "", zone_key("VISTA LEGRE ET. 2")).level == "sin_ubicar"  # stage


def test_hand_placed_zones_win(index):
    assert (
        add_manual_zones(
            index,
            [
                {"ubigeo": "130101", "zona": "EL SOL", "lat": -8.125, "lng": -79.035},
                {"ubigeo": "130101", "zona": "SIN PUNTO", "lat": None, "lng": None},
            ],
        )
        == 1
    )
    assert locate(index, "130101", "", zone_key("URB. EL SOL")).lng == pytest.approx(
        -79.035, abs=1e-4
    )


# ── Google locks ────────────────────────────────────────────────────────────
def _ok(query, key):
    return {
        "status": "OK",
        "results": [
            {"geometry": {"location": {"lat": -8.1, "lng": -79.0}, "location_type": "ROOFTOP"}}
        ],
    }


class Counter:
    def __init__(self):
        self.calls = 0

    def __call__(self, query, key):
        self.calls += 1
        return _ok(query, key)


def _paths(tmp_path: Path):
    return {"usage_path": tmp_path / "usage.json", "cache_path": tmp_path / "cache.parquet"}


def test_google_is_off_by_default(tmp_path):
    fetch = Counter()
    run = google.geocode(["a", "b"], api_key="k", fetch=fetch, dry_run=False, **_paths(tmp_path))
    assert fetch.calls == 0 and run.requested == 0
    assert not (tmp_path / "usage.json").exists()


def test_dry_run_only_counts(tmp_path):
    fetch = Counter()
    run = google.geocode(
        ["a", "b", "c"], max_requests=2, api_key="k", fetch=fetch, **_paths(tmp_path)
    )
    assert fetch.calls == 0 and run.would_request == 2 and run.not_requested == 1


def test_cap_cannot_be_raised():
    with pytest.raises(google.BudgetError):
        google.geocode(
            ["a"], max_requests=google.MONTHLY_CAP + 1, usage_path=Path("x"), cache_path=Path("y")
        )


def test_monthly_counter_stops_before_the_cap(tmp_path):
    now = datetime(2026, 12, 3, tzinfo=UTC)
    paths = _paths(tmp_path)
    paths["usage_path"].write_text(json.dumps({"2026-12": google.MONTHLY_CAP - 2}))
    fetch = Counter()
    run = google.geocode(
        ["a", "b", "c", "d"],
        max_requests=10,
        dry_run=False,
        api_key="k",
        fetch=fetch,
        now=now,
        **paths,
    )
    assert fetch.calls == 2 and run.not_requested == 2
    assert json.loads(paths["usage_path"].read_text())["2026-12"] == google.MONTHLY_CAP


def test_cached_answers_are_never_asked_again(tmp_path):
    fetch = Counter()
    kwargs = dict(max_requests=10, dry_run=False, api_key="k", fetch=fetch, **_paths(tmp_path))
    google.geocode(["a", "b"], **kwargs)
    run = google.geocode(["a", "b", "c"], **kwargs)
    assert fetch.calls == 3 and run.from_cache == 2
    assert run.results["a"] == (-8.1, -79.0)


def test_missing_key_never_calls(tmp_path):
    with pytest.raises(google.BudgetError):
        google.geocode(
            ["a"], max_requests=1, dry_run=False, api_key=None, fetch=Counter(), **_paths(tmp_path)
        )


def test_the_app_never_imports_google():
    src = Path(google.__file__).parents[1]
    for folder in ("api", "services", "agent", "repositories"):
        for path in (src / folder).rglob("*.py"):
            assert "geocode.google" not in path.read_text(encoding="utf-8"), path
