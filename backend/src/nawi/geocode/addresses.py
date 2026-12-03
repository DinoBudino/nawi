"""Match SUNAT written addresses to OpenStreetMap streets and neighbourhoods.

SUNAT gives no coordinates, only «vía + número + zona (urbanización, A.H.…) + mz/lote».
We place each business at the most precise level we can justify:

1. ``puerta_osm``: its trade name matches an OSM shop or office near the estimated point.
2. ``calle_urbanizacion``: the street exists in OSM; we take the stretch of that street
   closest to the urbanización.
3. ``calle``: a short street (≤ 1.5 km) without a known urbanización: its midpoint.
4. ``urbanizacion``: only the urbanización is known (most mz/lote addresses).
5. ``sin_ubicar``: nothing matched; the written address is kept.

Urbanización points come from OSM areas or, when OSM has none, from where the streets
that SUNAT lists for that urbanización meet. Distances are in metres on a local plane,
accurate enough at Trujillo's scale.
"""

from __future__ import annotations

import difflib
import math
import re
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field

import numpy as np
import shapely
from shapely import STRtree
from shapely.geometry import LineString, MultiLineString, MultiPoint, Point, shape
from shapely.ops import nearest_points

from nawi.text import normalize

LAT0 = -8.1  # local plane origin (Trujillo)
M_PER_DEG_LAT = 110_574.0
M_PER_DEG_LNG = 111_320.0 * math.cos(math.radians(LAT0))

SHORT_STREET_M = 1_500  # a street midpoint is a fair guess only for short streets
MAX_STREET_TO_ZONE_M = 1_200  # farther than this, the street is another one with that name
ZONE_FROM_STREETS_M = 400  # streets of one urbanización must meet within this distance
DOOR_MATCH_M = 300  # an OSM shop with the same name this close is the business itself
DISTRICT_TOLERANCE_M = 250
PLAZA_DE_ARMAS = (-79.02988, -8.11176)  # lng, lat

STREET_TYPES = {
    "av", "avenida", "jr", "jiron", "ca", "cal", "calle", "cl", "pj", "pje", "psje", "pasaje",
    "prol", "prolongacion", "carr", "carretera", "ovalo", "malecon", "alameda", "via", "paseo",
    "psj", "trv", "transversal", "plaza", "parque", "block",
}  # fmt: skip
TITLES = {
    "general", "gral", "mariscal", "mcal", "coronel", "crnel", "cnel", "presidente", "pdte",
    "doctor", "dr", "ingeniero", "ing", "capitan", "cap", "almirante", "alm", "teniente", "tnte",
    "monsenor", "mons", "padre", "sargento", "sgto", "comandante", "cmdte", "profesor", "prof",
}  # fmt: skip
ABBREVIATIONS = {"sta": "santa", "sto": "santo", "stgo": "santiago", "fco": "francisco"}
ZONE_WORDS = {
    "urbanizacion", "urb", "asentamiento", "humano", "aahh", "ah", "pueblo", "joven", "pj",
    "cooperativa", "coop", "conjunto", "habitacional", "residencial", "res", "sector", "sect",
    "barrio", "ba", "bar", "etapa", "et", "caserio", "cas", "centro", "poblado", "cp", "otr",
    "zona", "zon", "condominio", "cond", "asoc", "asociacion", "vivienda", "lotizacion", "lot",
    "fundo", "anexo", "ampliacion", "amp", "parcelacion", "programa", "pv",
}  # fmt: skip
EMPTY = {"", "-", "--", "---", "----", "s/n", "sn"}
LEGAL_SUFFIXES = re.compile(
    r"\b(s\.?\s?a\.?\s?c\.?|s\.?\s?r\.?\s?l\.?|e\.?\s?i\.?\s?r\.?\s?l\.?|s\.?\s?a\.?\s?a\.?|"
    r"s\.?\s?a\.?|sociedad anonima cerrada|sociedad comercial de responsabilidad limitada|"
    r"empresa individual de responsabilidad limitada)\s*$"
)


def _words(text: str) -> list[str]:
    text = normalize(text).replace("°", " ").replace("º", " ").replace("ª", " ")
    return re.findall(r"[a-z0-9]+", text)


def street_key(name: str, street_type: str = "") -> str:
    """'Avenida Gral. Teodoro Valcárcel' and ('AV.', 'TEODORO VALCARCEL') → 'teodoro valcarcel'."""
    del street_type  # SUNAT keeps the type apart; OSM puts it in the name (handled below)
    words = [ABBREVIATIONS.get(w, w) for w in _words(name)]
    while words and words[0] in STREET_TYPES:
        words = words[1:]
    words = [w for w in words if w not in TITLES]
    return " ".join(words)


ORDINALS = {
    "primera": "1", "segunda": "2", "tercera": "3", "cuarta": "4", "quinta": "5",
    "i": "1", "ii": "2", "iii": "3", "iv": "4", "v": "5", "vi": "6", "vii": "7", "viii": "8",
}  # fmt: skip
ORDINAL_SUFFIX = re.compile(r"^(\d+)(ra|ro|da|do|ta|to|va|vo|na|no|a|o)$")


def _number(word: str, first: bool) -> str:
    match = ORDINAL_SUFFIX.match(word)
    if match:
        return match.group(1)
    if not first and word in ORDINALS:  # "LAS AMERICAS I", "SAN ANDRES II ETAPA"
        return ORDINALS[word]
    return word


def zone_key(name: str) -> str:
    """'Urbanización San Isidro 2ª Etapa' and 'SAN ISIDRO ET. 2' → 'san isidro 2'."""
    words = [ABBREVIATIONS.get(w, w) for w in _words(name)]
    words = [w for w in words if w not in ZONE_WORDS]
    words = [_number(w, i == 0) for i, w in enumerate(words)]
    numbers = [w for w in words if w.isdigit()]
    names = [w for w in words if not w.isdigit()]
    return " ".join(names + numbers)


def zone_base(key: str) -> str:
    """The zone without its stage number: 'san isidro 2' → 'san isidro'."""
    return " ".join(w for w in key.split() if not w.isdigit())


def business_key(name: str) -> str:
    """A trade name without legal suffixes, for matching OSM shop names."""
    text = normalize(name).strip()
    if " - " in text:  # "RAZON SOCIAL - NOMBRE COMERCIAL": the trade name is the last part
        text = text.rsplit(" - ", 1)[-1]
    text = LEGAL_SUFFIXES.sub("", text).strip(" .,-")
    return " ".join(re.findall(r"[a-z0-9]+", text))


def to_xy(lng: float, lat: float) -> tuple[float, float]:
    return ((lng + 79.0) * M_PER_DEG_LNG, (lat - LAT0) * M_PER_DEG_LAT)


def to_lnglat(x: float, y: float) -> tuple[float, float]:
    return (x / M_PER_DEG_LNG - 79.0, y / M_PER_DEG_LAT + LAT0)


def _project_array(coords: np.ndarray) -> np.ndarray:
    return np.column_stack(
        ((coords[:, 0] + 79.0) * M_PER_DEG_LNG, (coords[:, 1] - LAT0) * M_PER_DEG_LAT)
    )


def _project(geom_lnglat: Iterable[tuple[float, float]]) -> list[tuple[float, float]]:
    return [to_xy(lng, lat) for lng, lat in geom_lnglat]


@dataclass
class Located:
    level: str
    lng: float | None = None
    lat: float | None = None


@dataclass
class OsmIndex:
    """Streets, areas and shops of OSM, grouped by district (ubigeo) and name key."""

    districts: dict[str, object]  # ubigeo → polygon in metres
    streets: dict[tuple[str, str], list[LineString]] = field(default_factory=dict)
    street_names: dict[str, list[str]] = field(default_factory=dict)  # ubigeo → keys
    zones: dict[tuple[str, str], Point] = field(default_factory=dict)
    zone_bases: dict[tuple[str, str], list[Point]] = field(default_factory=dict)
    shops: dict[str, list[Point]] = field(default_factory=dict)

    def district_of(self, point: Point) -> str | None:
        for ubigeo, polygon in self.districts.items():
            if polygon.contains(point):
                return ubigeo
        return None

    def in_district(self, point: Point, ubigeo: str) -> bool:
        polygon = self.districts.get(ubigeo)
        return polygon is None or polygon.distance(point) <= DISTRICT_TOLERANCE_M

    def street(self, ubigeo: str, key: str) -> list[LineString]:
        """Pieces of the named street in the district; a close spelling if the exact fails."""
        if not key:
            return []
        found = self.streets.get((ubigeo, key))
        if found:
            return found
        close = difflib.get_close_matches(key, self.street_names.get(ubigeo, []), n=1, cutoff=0.9)
        return self.streets.get((ubigeo, close[0]), []) if close else []

    def zone(self, ubigeo: str, key: str) -> Point | None:
        if not key:
            return None
        if (ubigeo, key) in self.zones:
            return self.zones[(ubigeo, key)]
        if len(key) >= 18:  # SUNAT cuts zone names at 25 characters
            starts = [p for (u, k), p in self.zones.items() if u == ubigeo and k.startswith(key)]
            if len(starts) == 1:
                return starts[0]
        bases = self.zone_bases.get((ubigeo, zone_base(key)), [])
        if len(bases) == 1:
            return bases[0]
        if bases:  # stages of one urbanización: their middle, if they lie together
            middle = MultiPoint(bases).centroid
            if max(p.distance(middle) for p in bases) <= 1_000:
                return middle
        return None


def build_index(
    districts_geojson: dict,
    streets_osm: dict,
    areas_osm: dict,
    shops_osm: dict,
    ubigeo_prefix: str = "1301",
) -> OsmIndex:
    """Index the raw Overpass answers and district polygons (all in lng/lat)."""
    districts = {}
    for feature in districts_geojson["features"]:
        ubigeo = str(feature["properties"].get("ubigeo", ""))
        if ubigeo.startswith(ubigeo_prefix):
            districts[ubigeo] = shapely.transform(shape(feature["geometry"]), _project_array)
    index = OsmIndex(districts=districts)

    pieces: dict[tuple[str, str], list[LineString]] = defaultdict(list)
    for element in streets_osm["elements"]:
        coords = [(g["lon"], g["lat"]) for g in element.get("geometry", [])]
        key = street_key(element.get("tags", {}).get("name", ""))
        if len(coords) < 2 or not key:
            continue
        line = LineString(_project(coords))
        ubigeo = index.district_of(line.interpolate(0.5, normalized=True))
        if ubigeo:
            pieces[(ubigeo, key)].append(line)
    index.streets = dict(pieces)
    names: dict[str, list[str]] = defaultdict(list)
    for ubigeo, key in pieces:
        names[ubigeo].append(key)
    index.street_names = dict(names)

    for element in areas_osm["elements"]:
        lat = element.get("lat", element.get("center", {}).get("lat"))
        lng = element.get("lon", element.get("center", {}).get("lon"))
        key = zone_key(element.get("tags", {}).get("name", ""))
        if lat is None or lng is None or len(key) < 3:
            continue
        point = Point(to_xy(lng, lat))
        ubigeo = index.district_of(point)
        if ubigeo:
            index.zones.setdefault((ubigeo, key), point)
    # SUNAT writes the historic centre as zone «TRUJILLO» or «CERCADO»: anchor it on the
    # Plaza de Armas, so a street there resolves to its stretch inside the centre.
    plaza = Point(to_xy(*PLAZA_DE_ARMAS))
    for key in ("trujillo", "cercado", "cercado trujillo", "centro historico", "centro"):
        index.zones.setdefault(("130101", key), plaza)
    _rebuild_bases(index)

    shops: dict[str, list[Point]] = defaultdict(list)
    for element in shops_osm["elements"]:
        lat = element.get("lat", element.get("center", {}).get("lat"))
        lng = element.get("lon", element.get("center", {}).get("lon"))
        key = business_key(element.get("tags", {}).get("name", ""))
        if lat is not None and lng is not None and len(key) >= 4:
            shops[key].append(Point(to_xy(lng, lat)))
    index.shops = dict(shops)
    return index


def _rebuild_bases(index: OsmIndex) -> None:
    bases: dict[tuple[str, str], list[Point]] = defaultdict(list)
    for (ubigeo, key), point in index.zones.items():
        bases[(ubigeo, zone_base(key))].append(point)
    index.zone_bases = dict(bases)


def infer_zones(index: OsmIndex, zone_streets: dict[tuple[str, str], set[str]]) -> int:
    """Estimate urbanizaciones that OSM lacks from where their streets meet.

    ``zone_streets`` maps (ubigeo, zone key) to the street keys SUNAT lists in that zone.
    For each, we pick the vertex of those streets closest (by median) to all the others;
    it is accepted only if the streets really meet there. Returns zones added.
    """
    added = 0
    for (ubigeo, key), street_keys in zone_streets.items():
        if not key or (ubigeo, key) in index.zones:
            continue
        geoms = []
        for street in street_keys:
            lines = index.street(ubigeo, street)
            if lines:
                geoms.append(MultiLineString(lines) if len(lines) > 1 else lines[0])
        if len(geoms) < 2:
            continue
        best: tuple[float, Point] | None = None
        for i, point in _candidates(geoms):
            others = sorted(min(g.distance(point), 3_000) for j, g in enumerate(geoms) if j != i)
            score = others[len(others) // 2]
            if best is None or score < best[0]:
                best = (score, point)
        if best and best[0] <= ZONE_FROM_STREETS_M and index.in_district(best[1], ubigeo):
            index.zones[(ubigeo, key)] = best[1]
            added += 1
    _rebuild_bases(index)
    return added


def _candidates(geoms: list) -> Iterable[tuple[int, Point]]:
    """Vertices of each street and the points where two of them cross."""
    for i, geom in enumerate(geoms):
        for line in geom.geoms if isinstance(geom, MultiLineString) else [geom]:
            for x, y in line.coords:
                yield i, Point(x, y)
        for other in geoms[i + 1 :]:
            crossing = geom.intersection(other)
            points = getattr(crossing, "geoms", [crossing])
            for p in points:
                if isinstance(p, Point) and not p.is_empty:
                    yield i, p


def _closest_piece(lines: list[LineString], target: Point) -> tuple[float, Point]:
    tree = STRtree(lines)
    nearest = lines[int(tree.nearest(target))]
    point = nearest_points(nearest, target)[0]
    return point.distance(target), point


def _street_extent(lines: list[LineString]) -> float:
    minx, miny, maxx, maxy = MultiLineString(lines).bounds
    return math.hypot(maxx - minx, maxy - miny)


def _same_named_groups(lines: list[LineString]) -> int:
    """How many separate streets share the name (pieces more than 300 m apart)."""
    groups: list[list[LineString]] = []
    for line in lines:
        for group in groups:
            if any(line.distance(other) < 300 for other in group):
                group.append(line)
                break
        else:
            groups.append([line])
    return len(groups)


def locate(
    index: OsmIndex,
    ubigeo: str,
    street: str,
    zone: str,
    name: str = "",
) -> Located:
    """Best OSM-based position for one SUNAT address (keys already normalised)."""
    lines = index.street(ubigeo, street)
    zone_point = index.zone(ubigeo, zone)
    point: Point | None = None
    level = "sin_ubicar"
    if lines and zone_point is not None:
        distance, on_street = _closest_piece(lines, zone_point)
        if distance <= MAX_STREET_TO_ZONE_M:
            point, level = on_street, "calle_urbanizacion"
        else:
            point, level = zone_point, "urbanizacion"
    elif lines:
        if _street_extent(lines) <= SHORT_STREET_M and _same_named_groups(lines) == 1:
            merged = MultiLineString(lines)
            point, level = merged.centroid, "calle"
            point = _closest_piece(lines, point)[1]
    elif zone_point is not None:
        point, level = zone_point, "urbanizacion"

    if point is not None and not index.in_district(point, ubigeo):
        point, level = None, "sin_ubicar"

    shop_key = business_key(name) if name else ""
    candidates = index.shops.get(shop_key, []) if len(shop_key) >= 4 else []
    if candidates:
        if point is not None:
            near = [c for c in candidates if c.distance(point) <= DOOR_MATCH_M]
            if near:
                point, level = near[0], "puerta_osm"
        elif len(candidates) == 1 and index.in_district(candidates[0], ubigeo):
            point, level = candidates[0], "puerta_osm"

    if point is None:
        return Located("sin_ubicar")
    lng, lat = to_lnglat(point.x, point.y)
    return Located(level, round(lng, 6), round(lat, 6))
