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
from collections import Counter, defaultdict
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
# Fuzzy door match: words that say what a business is, not which one it is. A shop's name
# counts only if its remaining words are in the SUNAT name and one of them is rare in the
# registry (a brand, not a surname): «GRUPO OTIPLAST E.I.R.L.» ~ «Otiplast».
NAME_FILLER = set(
    [
        "de",
        "del",
        "la",
        "el",
        "los",
        "las",
        "y",
        "e",
        "sac",
        "srl",
        "eirl",
        "sa",
        "s",
        "a",
        "c",
        "r",
        "l",
        "empresa",
        "negocios",
        "inversiones",
        "servicios",
        "corporacion",
        "grupo",
        "comercial",
        "multiservicios",
        "instituto",
        "colegio",
        "parroquia",
        "asociacion",
        "vivienda",
        "centro",
        "educacion",
        "superior",
        "tecnologico",
        "municipalidad",
        "distrital",
        "provincial",
        "gerencia",
        "regional",
        "gobierno",
        "importaciones",
        "peru",
        "trujillo",
        "libertad",
        "san",
        "santa",
        "santo",
        "sede",
        "central",
        "clinica",
        "clinico",
        "botica",
        "farmacia",
        "restaurant",
        "restaurante",
        "hotel",
        "tienda",
        "bodega",
        "laboratorio",
        "repuestos",
        "servicio",
        "tecnico",
        "novedades",
        "transportes",
        "agencia",
        "viajes",
        "turismo",
        "universidad",
        "privada",
        "educativa",
        "institucion",
        "ugel",
        "gestion",
        "local",
        "comercio",
        "produccion",
        "lubricantes",
        "vidrieria",
        "construcciones",
        "asociados",
        "estudio",
        "juridico",
        "abogados",
        "libreria",
        "bazar",
        "escuela",
        "camara",
        "ferreteria",
        "distribuidora",
        "representaciones",
        "comercializadora",
        "automotriz",
        "import",
        "export",
        "group",
        "hnos",
        "industria",
        "industrias",
        "industrial",
        "integral",
        "integrales",
        "virgen",
        "puerta",
        "nuevo",
        "nueva",
        "villa",
        "mar",
        "motors",
        "service",
        "tours",
        "talentos",
        "maquinarias",
        "industriales",
        "llantas",
        "ingenieria",
        "optica",
        "unidad",
        "esperanza",
    ]
)
RARE_NAME_WORD = 3  # in at most this many registry names
SPELLING_WORD_RATIO = 0.85  # «proteino» ~ «proteina», words of 6+ letters only
DISTRICT_TOLERANCE_M = 250
NEIGHBOUR_ZONE_M = 2_000  # SUNAT keeps old ubigeos (Alto Trujillo was part of El Porvenir)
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
    "fundo", "anexo", "ampliacion", "amp", "parcelacion", "programa", "pv", "zn",
    "semi", "rustica", "semirustica", "cpme", "cpm",
}  # fmt: skip
ZONE_PREFIXES = {"cv", "ch", "cpme", "cpm"}  # «C.V. COVICORTI», «CPME. ALTO TRUJILLO»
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
    raw = [ABBREVIATIONS.get(w, w) for w in _words(name)]
    while raw and (raw[0] in ZONE_PREFIXES or (len(raw[0]) == 1 and raw[0].isalpha())):
        raw = raw[1:]
    words = [w for w in raw if w not in ZONE_WORDS]
    if not words and "centro" in raw:  # «CENTRO»: the historic centre (see build_index)
        return "centro"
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
    default_zones: dict[str, Point] = field(default_factory=dict)  # used when no zone is written
    _cache: dict[tuple[str, str], Point | None] = field(default_factory=dict, repr=False)

    def district_of(self, point: Point) -> str | None:
        for ubigeo, polygon in self.districts.items():
            if polygon.contains(point):
                return ubigeo
        return None

    def in_district(
        self, point: Point, ubigeo: str, tolerance: float = DISTRICT_TOLERANCE_M
    ) -> bool:
        polygon = self.districts.get(ubigeo)
        return polygon is None or polygon.distance(point) <= tolerance

    def street(self, ubigeo: str, key: str, *, by_surname: bool = True) -> list[LineString]:
        """Pieces of the named street in the district; a close spelling if the exact fails.

        SUNAT often writes only the surname («ORBEGOSO» for «Luis José de Orbegoso»): when
        exactly one street of the district ends in those words, it is that one. Zone
        inference turns this off (`by_surname=False`): a loose match there would move whole
        urbanizaciones, not just one business.
        """
        if not key:
            return []
        found = self.streets.get((ubigeo, key))
        if found:
            return found
        names = self.street_names.get(ubigeo, [])
        close = difflib.get_close_matches(key, names, n=1, cutoff=0.9)
        if close:
            return self.streets.get((ubigeo, close[0]), [])
        if by_surname and len(key) >= 5:
            ends = [name for name in names if name.endswith(" " + key)]
            if len(ends) == 1:
                return self.streets[(ubigeo, ends[0])]
        return []

    def zone(self, ubigeo: str, key: str) -> Point | None:
        if (ubigeo, key) not in self._cache:
            self._cache[(ubigeo, key)] = self._lookup(ubigeo, key)
        return self._cache[(ubigeo, key)]

    def _lookup(self, ubigeo: str, key: str) -> Point | None:
        point = self._zone(ubigeo, key)
        words = key.split()
        cut = len(words) >= 3 and not words[-1].isdigit() and ARTICLES.isdisjoint(words[-2:])
        if point is None and cut:  # «… ALTO TRUJILLO BARRI»: last word cut by SUNAT
            point = self._zone(ubigeo, " ".join(words[:-1]))
        return point

    def foreign_zone(self, ubigeo: str, key: str) -> tuple[str, Point] | None:
        """The zone in a neighbouring district, when SUNAT keeps an old ubigeo for it."""
        home = self.districts.get(ubigeo)
        if not key or home is None:
            return None
        found = [(u, p) for u in self.districts if u != ubigeo and (p := self.zone(u, key))]
        if len(found) == 1 and home.distance(found[0][1]) <= NEIGHBOUR_ZONE_M:
            return found[0]
        return None

    def _zone(self, ubigeo: str, key: str) -> Point | None:
        if not key:
            return None
        if (ubigeo, key) in self.zones:
            return self.zones[(ubigeo, key)]
        if len(key) >= 18:  # SUNAT cuts zone names at 25 characters
            starts = [p for (u, k), p in self.zones.items() if u == ubigeo and k.startswith(key)]
            if starts:
                return _together(starts)
        bases = self.zone_bases.get((ubigeo, zone_base(key)), [])
        if bases:
            return _together(bases)
        spelled = self._same_spelling(ubigeo, key)
        return self.zones[(ubigeo, spelled)] if spelled else None

    def _same_spelling(self, ubigeo: str, key: str) -> str | None:
        """A known zone written slightly differently: «MONTEMAR» = «Monte Mar», «WINCHANZAO» =
        «Wichanzao». Stage numbers must be equal and only one candidate may qualify."""
        words = key.split()
        numbers = [w for w in words if w.isdigit()]
        target = _compact(key)
        if len(target) < 8 or words[-1] in ARTICLES:  # «LAS PALMERAS DE …»: cut, not misspelt
            return None
        found = [
            k for u, k in self.zones
            if u == ubigeo and [w for w in k.split() if w.isdigit()] == numbers
            and _misspelt(target, _compact(k))
        ]  # fmt: skip
        return found[0] if len(found) == 1 else None


SPELLING_RATIO = 0.92
ARTICLES = {"el", "la", "los", "las", "de", "del"}


def _misspelt(a: str, b: str) -> bool:
    """Same name with a typo or a missing article; a prefix is a cut name, not a typo."""
    if a == b:
        return True
    if a.startswith(b) or b.startswith(a):
        return False
    return difflib.SequenceMatcher(None, a, b).ratio() >= SPELLING_RATIO


def _compact(key: str) -> str:
    """'las torres de quevedo 2' → 'torresquevedo' (no articles, numbers or spaces)."""
    return "".join(w for w in key.split() if w not in ARTICLES and not w.isdigit())


def _together(points: list[Point], within: float = 1_000) -> Point | None:
    """One point, or the middle of several (stages of one urbanización) if they lie together."""
    if len(points) == 1:
        return points[0]
    middle = MultiPoint(points).centroid
    return middle if max(p.distance(middle) for p in points) <= within else None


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
    index.default_zones["130101"] = plaza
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
    index._cache.clear()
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
            lines = index.street(ubigeo, street, by_surname=False)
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


LANDMARK_CLUSTER_M = 600  # landmarks named after one zone must lie together


def name_words(key: str) -> set[str]:
    """The words of a business key that tell one business from another."""
    return {w for w in key.split() if len(w) > 2 and w not in NAME_FILLER}


def name_frequency(keys: Iterable[str]) -> Counter[str]:
    """In how many registry names each word appears."""
    return Counter(w for key in keys for w in set(key.split()))


def _same_word(a: str, b: str) -> bool:
    if a == b:
        return True
    return min(len(a), len(b)) >= 6 and (
        difflib.SequenceMatcher(None, a, b).ratio() >= SPELLING_WORD_RATIO
    )


def same_business(registry_key: str, shop_key: str, frequency: Counter[str]) -> bool:
    """Whether an OSM shop name is a short form of a SUNAT name (see ``NAME_FILLER``)."""
    ours, theirs = name_words(registry_key), name_words(shop_key)
    shared = ours & theirs
    if not any(frequency[w] <= RARE_NAME_WORD for w in shared):
        return False
    if len(theirs) == 1:
        return theirs == ours and len(next(iter(theirs))) >= 6
    return all(w in shared or any(_same_word(w, o) for o in ours - shared) for w in theirs)


def fuzzy_doors(
    index: OsmIndex, rows: list[tuple[str, float | None, float | None]]
) -> dict[int, Point]:
    """Row → OSM shop for businesses whose name is a fuzzy match of one shop nearby.

    ``rows`` are (business key, lng, lat) of businesses already placed. A business with two
    candidate shops, or a shop claimed by two businesses, is left as it was.
    """
    shops = [(key, p) for key, points in index.shops.items() for p in points]
    if not shops:
        return {}
    tree = STRtree([p for _, p in shops])
    frequency = name_frequency(key for key, _, _ in rows)
    claims: dict[int, int] = {}
    for i, (key, lng, lat) in enumerate(rows):
        if lng is None or lat is None or len(key) < 6:
            continue
        point = Point(to_xy(lng, lat))
        near = tree.query(point.buffer(DOOR_MATCH_M))
        hits = [
            j for j in near
            if shops[j][1].distance(point) <= DOOR_MATCH_M
            and same_business(key, shops[j][0], frequency)
        ]  # fmt: skip
        if len(hits) == 1:
            claims[i] = int(hits[0])
    taken = Counter(claims.values())
    return {i: shops[j][1] for i, j in claims.items() if taken[j] == 1}


def landmark_points(landmarks_osm: dict) -> list[tuple[str, Point]]:
    """Named schools, markets, parks, churches… as (normalised name, point in metres)."""
    points = []
    for element in landmarks_osm["elements"]:
        lat = element.get("lat", element.get("center", {}).get("lat"))
        lng = element.get("lon", element.get("center", {}).get("lon"))
        words = _words(element.get("tags", {}).get("name", ""))
        if lat is not None and lng is not None and words:
            points.append((f" {' '.join(words)} ", Point(to_xy(lng, lat))))
    return points


def infer_zones_from_landmarks(
    index: OsmIndex, keys: Iterable[tuple[str, str]], landmarks: list[tuple[str, Point]]
) -> int:
    """Place urbanizaciones that OSM lacks by the landmarks named after them.

    «I.E. Ingeniería» or «Mercado Zonal El Cortijo» sit in the urbanización of that name.
    A zone is accepted only if every matching landmark is in its district and they lie
    within ``LANDMARK_CLUSTER_M`` of their middle; otherwise the name is ambiguous.
    """
    added = 0
    for ubigeo, key in keys:
        if len(key) < 6 or index.zone(ubigeo, key) is not None:
            continue
        base = zone_base(key)
        # Whole words; SUNAT may cut the last word at 25 characters, so 3+ words may end
        # in a prefix («victor raul haya de la to» → «… de la torre»).
        needles = [f" {base} "] + ([f" {base}"] if len(base.split()) >= 3 else [])
        for needle in needles:
            found = [p for text, p in landmarks if needle in text and index.in_district(p, ubigeo)]
            if not found:
                continue
            middle = MultiPoint(found).centroid if len(found) > 1 else found[0]
            if max(p.distance(middle) for p in found) <= LANDMARK_CLUSTER_M:
                index.zones[(ubigeo, key)] = middle
                added += 1
            break
    _rebuild_bases(index)
    return added


def add_manual_zones(index: OsmIndex, rows: Iterable[dict]) -> int:
    """Zones placed by hand (ubigeo, zona, lat, lng); they win over every other source."""
    added = 0
    for row in rows:
        key = zone_key(str(row.get("zona", "")))
        try:
            lat, lng = float(row["lat"]), float(row["lng"])
        except (KeyError, TypeError, ValueError):
            continue
        if key and not (math.isnan(lat) or math.isnan(lng)):
            index.zones[(str(row["ubigeo"]), key)] = Point(to_xy(lng, lat))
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
    tolerance = DISTRICT_TOLERANCE_M
    if zone_point is None and (foreign := index.foreign_zone(ubigeo, zone)):
        other, zone_point = foreign
        lines = lines or index.street(other, street)
        tolerance = NEIGHBOUR_ZONE_M
    point: Point | None = None
    level = "sin_ubicar"
    if lines and zone_point is not None:
        distance, on_street = _closest_piece(lines, zone_point)
        if distance <= MAX_STREET_TO_ZONE_M:
            point, level = on_street, "calle_urbanizacion"
        else:
            point, level = zone_point, "urbanizacion"
    elif lines:
        centre = index.default_zones.get(ubigeo) if not zone else None
        if _street_extent(lines) <= SHORT_STREET_M and _same_named_groups(lines) == 1:
            merged = MultiLineString(lines)
            point, level = merged.centroid, "calle"
            point = _closest_piece(lines, point)[1]
        elif centre is not None:
            # No zone written: a long street is placed on its stretch by the centre, if near.
            distance, on_street = _closest_piece(lines, centre)
            if distance <= MAX_STREET_TO_ZONE_M:
                point, level = on_street, "calle"
    elif zone_point is not None:
        point, level = zone_point, "urbanizacion"

    if point is not None and not index.in_district(point, ubigeo, tolerance):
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
