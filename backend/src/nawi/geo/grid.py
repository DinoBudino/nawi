"""H3 grid covering Trujillo metropolitan area.

Geometry only: no data about people or businesses lives here.
"""

import h3
from shapely.geometry import Point, Polygon

LatLng = tuple[float, float]

# Approximate outline of Trujillo metropolitan area as (lat, lng). To be replaced by the
# INEI district boundaries once the census source is implemented.
TRUJILLO_OUTLINE: list[LatLng] = [
    (-7.995, -79.060),
    (-8.020, -78.960),
    (-8.075, -78.955),
    (-8.140, -78.990),
    (-8.175, -79.040),
    (-8.150, -79.075),
    (-8.110, -79.080),
    (-8.080, -79.130),
    (-8.050, -79.140),
    (-8.030, -79.090),
]


# (south, west, north, east): Trujillo province with a margin, to clip national sources.
TRUJILLO_BBOX = (-8.30, -79.20, -7.90, -78.80)


def in_bbox(lat, lng, bbox: tuple[float, float, float, float] = TRUJILLO_BBOX):
    """Vectorised test (works on numbers, numpy arrays and pandas Series)."""
    south, west, north, east = bbox
    return (lat >= south) & (lat <= north) & (lng >= west) & (lng <= east)


def cells(resolution: int = 8, outline: list[LatLng] = TRUJILLO_OUTLINE) -> list[str]:
    """H3 indexes whose centroid falls inside the outline, sorted for stable output."""
    return sorted(h3.polygon_to_cells(h3.LatLngPoly(outline), resolution))


def boundary(cell: str) -> list[LatLng]:
    """Hexagon vertices as (lat, lng)."""
    return list(h3.cell_to_boundary(cell))


def to_polygon(cell: str) -> Polygon:
    """Hexagon as a shapely polygon in (lng, lat) order, ready for PostGIS (SRID 4326)."""
    return Polygon([(lng, lat) for lat, lng in boundary(cell)])


def to_centroid(cell: str) -> Point:
    lat, lng = h3.cell_to_latlng(cell)
    return Point(lng, lat)
