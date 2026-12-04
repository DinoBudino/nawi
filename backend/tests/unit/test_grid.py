import pytest

from nawi.geo.grid import boundary, cells, to_centroid, to_polygon


def test_grid_covers_trujillo():
    grid = cells(8)
    assert 100 < len(grid) < 2000
    assert grid == sorted(grid)


def test_geometries_are_lng_lat():
    cell = cells(8)[0]
    assert len(boundary(cell)) == 6
    polygon, centroid = to_polygon(cell), to_centroid(cell)
    assert polygon.is_valid
    assert polygon.contains(centroid)
    assert -80 < centroid.x < -78  # longitude first, as PostGIS expects


def test_coastal_cell_counts_and_draws_only_its_land():
    import h3
    from shapely.geometry import box

    from nawi.geo.grid import to_polygon
    from nawi.modeling.cells import _land

    cell = h3.latlng_to_cell(-8.1, -79.03, 8)
    hexagon = to_polygon(cell)
    west, south, east, north = hexagon.bounds
    inland = box(west - 1, south - 1, east + 1, north + 1)
    assert _land(cell, inland) == (1.0, None)

    middle = (west + east) / 2  # the sea is everything west of the middle
    coast = box(middle, south - 1, east + 1, north + 1)
    share, outline = _land(cell, coast)
    assert share == pytest.approx(0.5, abs=0.05)
    assert outline and min(x for x, _ in outline) >= middle - 1e-6  # rounded to 6 decimals
