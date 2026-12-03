"""Address matching with OSM and the locks around Google Geocoding."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from nawi.geocode import google
from nawi.geocode.addresses import (
    build_index,
    business_key,
    infer_zones,
    locate,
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
    assert locate(index, "130101", street_key("LARGA"), "").level == "sin_ubicar"


def test_zone_only_and_nothing(index):
    assert locate(index, "130101", "", zone_key("EL SOL")).level == "urbanizacion"
    assert locate(index, "130101", "calle inexistente", "").level == "sin_ubicar"


def test_shop_with_same_name_nearby_is_the_door(index):
    found = locate(
        index, "130101", street_key("LARGA"), zone_key("EL SOL"), "MI PAN S.A.C. - PANADERIA MI PAN"
    )
    assert found.level == "puerta_osm"


def test_zone_inferred_where_its_streets_meet(index):
    added = infer_zones(index, {("130101", "las flores"): {"corta", "larga"}})
    assert added == 1
    found = locate(index, "130101", "", "las flores")
    assert found.level == "urbanizacion"
    assert found.lng == pytest.approx(-79.02, abs=1e-3)  # the crossing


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
