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
