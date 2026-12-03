"""District taxpayers spread over cells by where businesses were located (option 2b)."""

import h3
import pandas as pd
import pytest

from nawi.modeling.cells import spread_by_location

CENTER = h3.latlng_to_cell(-8.11, -79.03, 8)
RING = [c for c in h3.grid_disk(CENTER, 1) if c != CENTER]
FAR = h3.latlng_to_cell(-8.07, -79.05, 8)  # another district


def _cells():
    rows = [{"h3": CENTER, "ubigeo": "130101", "taxpayers": 70.0}]
    rows += [{"h3": c, "ubigeo": "130101", "taxpayers": 5.0} for c in RING]  # 100 in total
    rows += [{"h3": FAR, "ubigeo": "130104", "taxpayers": 40.0}]
    return pd.DataFrame(rows)


def _at(cell, n, level="calle", ubigeo="130101"):
    lat, lng = h3.cell_to_latlng(cell)
    return [{"ubigeo": ubigeo, "geocode_level": level, "lat": lat, "lng": lng}] * n


def _unplaced(n, ubigeo="130101"):
    return [{"ubigeo": ubigeo, "geocode_level": "sin_ubicar", "lat": None, "lng": None}] * n


def test_district_totals_are_kept():
    cells = _cells()
    located = pd.DataFrame(_at(RING[0], 8) + _unplaced(2))
    spread = spread_by_location(cells, located)
    by_district = spread.groupby(cells["ubigeo"]).sum()
    assert by_district["130101"] == pytest.approx(100)
    assert by_district["130104"] == pytest.approx(40)  # no located business: unchanged


def test_placed_share_follows_the_businesses():
    cells = _cells()
    # 80 % placed, all in one ring cell; 20 % unplaced keep the building split.
    located = pd.DataFrame(_at(RING[0], 8) + _unplaced(2))
    spread = spread_by_location(cells, located).set_axis(cells["h3"])
    assert spread[RING[0]] == pytest.approx(100 * (0.8 + 0.2 * 0.05))
    assert spread[CENTER] == pytest.approx(100 * 0.2 * 0.70)


def test_urbanizacion_points_are_shared_with_neighbours():
    cells = _cells()
    located = pd.DataFrame(_at(CENTER, 7, level="urbanizacion"))
    spread = spread_by_location(cells, located).set_axis(cells["h3"])
    assert spread[CENTER] == pytest.approx(100 / 7)
    assert all(spread[c] == pytest.approx(100 / 7) for c in RING)
