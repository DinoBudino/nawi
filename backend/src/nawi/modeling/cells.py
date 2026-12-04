"""Features per H3 cell of Trujillo, built from the processed sources.

Population: Meta points (30 m) summed per cell and rescaled so each district adds up to its
2024 population. Businesses: SUNAT active taxpayers of the district, plus OSM businesses. The
district total is spread over its cells by where its businesses were located from their
written address (`spread_by_location`); the share that could not be located is spread by
buildings (Open Buildings). Access: minutes to each Caja Trujillo branch over the OSM road
network (`nawi.geo.roads`); without the network file, straight-line distance x 1.35 at
20 km/h. Competition: banks and
ATMs of other institutions (OSM) within ~1 km. Financial access: closeness to the 5
nearest banks, ATMs or branches of any institution (see scoring.financial_access).
"""

import geopandas as gpd
import h3
import numpy as np
import pandas as pd
import shapely

from nawi.geo.branches import TRUJILLO_BRANCHES
from nawi.geo.grid import to_polygon
from nawi.geo.roads import RoadGraph
from nawi.modeling.scoring import financial_access

PROVINCE = "TRUJILLO"
MIN_POPULATION = 100  # cells with fewer people are desert, sea or farmland
MIN_LAND_KM2 = 0.05  # as for districts: a sliver of land must not make density explode
FULL_LAND = 0.98  # a cell with less land than this is drawn clipped at the coast
OUTLINE_TOLERANCE = 0.00003  # degrees (~3 m): simplify the clipped outline
DETOUR = 1.35  # road distance / straight-line distance
URBAN_KMH = 20.0  # effective speed in city traffic
COMPETITION_KM = 1.0
EARTH_KM = 6371.0
# Alto Trujillo (2021) was split from El Porvenir; older estimates (2024) count its people
# under El Porvenir. The 2025 census has its own figure; development indicators do not.
NEW_DISTRICT_PARENT = {"130112": "130102"}


def _haversine_km(lat1, lng1, lat2, lng2):
    lat1, lng1, lat2, lng2 = map(np.radians, (lat1, lng1, lat2, lng2))
    a = (
        np.sin((lat2 - lat1) / 2) ** 2
        + np.cos(lat1) * np.cos(lat2) * np.sin((lng2 - lng1) / 2) ** 2
    )
    return 2 * EARTH_KM * np.arcsin(np.sqrt(a))


def _to_cell(df: pd.DataFrame, resolution: int) -> pd.Series:
    return pd.Series(
        [h3.latlng_to_cell(lat, lng, resolution) for lat, lng in zip(df.lat, df.lng, strict=True)],
        index=df.index,
    )


def _land(cell: str, land) -> tuple[float, list[list[float]] | None]:
    """Share of the hexagon on land, and its outline clipped at the coast when it matters.

    The outline is (lng, lat) pairs of the largest land piece; None for an inland cell, which
    is drawn as its plain hexagon.
    """
    hexagon = to_polygon(cell)  # (lng, lat)
    if shapely.contains(land, hexagon):
        return 1.0, None
    piece = shapely.intersection(hexagon, land)
    share = piece.area / hexagon.area
    if share >= FULL_LAND or piece.is_empty:
        return share, None
    polygons = [g for g in getattr(piece, "geoms", [piece]) if g.geom_type == "Polygon"]
    largest = max(polygons, key=lambda g: g.area, default=None)
    if largest is None:
        return share, None
    ring = largest.simplify(OUTLINE_TOLERANCE).exterior.coords[:-1]
    return share, [[round(x, 6), round(y, 6)] for x, y in ring]


def _points(df: pd.DataFrame) -> gpd.GeoDataFrame:
    return gpd.GeoDataFrame(df, geometry=gpd.points_from_xy(df.lng, df.lat), crs="EPSG:4326")


def build_cells(
    districts: gpd.GeoDataFrame,
    meta: pd.DataFrame,
    buildings: pd.DataFrame,
    osm: pd.DataFrame,
    taxpayers: pd.DataFrame,
    resolution: int = 8,
    located: pd.DataFrame | None = None,
    roads: RoadGraph | None = None,
) -> pd.DataFrame:
    """One row per populated H3 cell of Trujillo province with model and score features.

    `located`: SUNAT businesses placed from their address (ubigeo, geocode_level, lat, lng);
    without it, district totals are spread by buildings only. `roads`: the road network for
    travel minutes; without it, a straight-line estimate.
    """
    province = districts[districts["province"] == PROVINCE].to_crs("EPSG:4326")
    zones = province[["ubigeo", "district", "population", "geometry"]]

    # Population: Meta points → district → scaled to the official figure (Censo 2025).
    people = gpd.sjoin(_points(meta), zones, how="inner", predicate="within")
    people["h3"] = _to_cell(people, resolution)
    official = zones.set_index("ubigeo")["population"]
    # A district without its own figure shares its parent's (scaled together).
    merge = {
        child: parent
        for child, parent in NEW_DISTRICT_PARENT.items()
        if official.get(child, 0) <= 0
    }
    people["scale_group"] = people["ubigeo"].replace(merge)
    meta_total = people.groupby("scale_group")["population_left"].sum()
    factor = (official / meta_total).dropna()
    people["people"] = people["population_left"] * people["scale_group"].map(factor)

    by_cell = people.groupby(["h3", "ubigeo"])["people"].sum().reset_index()
    main = by_cell.sort_values("people").drop_duplicates("h3", keep="last")
    cells = (
        by_cell.groupby("h3")["people"]
        .sum()
        .rename("population")
        .to_frame()
        .join(main.set_index("h3")["ubigeo"])
        .reset_index()
    )

    # Buildings and OSM points per cell.
    b = buildings.copy()
    b["h3"] = _to_cell(b, resolution)
    built = b.groupby("h3").agg(buildings=("area_m2", "size"), built_area_m2=("area_m2", "sum"))
    o = osm.copy()
    o["h3"] = _to_cell(o, resolution)
    biz = o[o["kind"] == "business"].groupby("h3").size().rename("osm_businesses")
    cells = cells.join(built, on="h3").join(biz, on="h3")
    cells[["buildings", "built_area_m2", "osm_businesses"]] = cells[
        ["buildings", "built_area_m2", "osm_businesses"]
    ].fillna(0)

    # SUNAT taxpayers of each district spread by buildings.
    active = taxpayers.set_index("ubigeo")["active_taxpayers"]
    share = cells["buildings"] / cells.groupby("ubigeo")["buildings"].transform("sum").replace(0, 1)
    cells["taxpayers"] = cells["ubigeo"].map(active).fillna(0) * share

    cells = cells[cells["population"] >= MIN_POPULATION].copy()
    centers = np.array([h3.cell_to_latlng(c) for c in cells["h3"]])
    cells["lat"], cells["lng"] = centers[:, 0], centers[:, 1]
    # Density counts land only: a coastal hexagon is partly sea (Buenos Aires, Huanchaco).
    land = shapely.union_all(province.geometry.to_numpy())
    shapely.prepare(land)
    cells["land_share"], cells["outline"] = zip(*(_land(c, land) for c in cells["h3"]), strict=True)
    cells["area_km2"] = [
        max(h3.cell_area(c, unit="km^2") * share, MIN_LAND_KM2)
        for c, share in zip(cells["h3"], cells["land_share"], strict=True)
    ]

    # Access: nearest Caja Trujillo branch.
    blat = np.array([b.lat for b in TRUJILLO_BRANCHES])
    blng = np.array([b.lng for b in TRUJILLO_BRANCHES])
    dist = _haversine_km(
        cells["lat"].to_numpy()[:, None], cells["lng"].to_numpy()[:, None], blat, blng
    )
    if roads is not None:
        minutes = roads.minutes(np.column_stack((blat, blng)), centers)
    else:
        minutes = dist * DETOUR / URBAN_KMH * 60
    nearest = minutes.argmin(axis=1)
    cells["branch_km"] = dist[np.arange(len(dist)), nearest]
    cells["nearest_branch"] = [TRUJILLO_BRANCHES[i].name for i in nearest]
    cells["minutes_to_branch"] = minutes.min(axis=1)
    # Minutes to every branch: an advisor works from their own branch, not the nearest one.
    minutes = np.round(minutes, 1)
    names = [b.name for b in TRUJILLO_BRANCHES]
    cells["minutes_by_branch"] = [dict(zip(names, row.tolist(), strict=True)) for row in minutes]

    # Competition: other institutions' banks/ATMs within ~1 km.
    fin = osm[(osm["kind"] == "financial") & ~osm["name"].str.lower().str.contains("caja trujillo")]
    fd = _haversine_km(
        cells["lat"].to_numpy()[:, None],
        cells["lng"].to_numpy()[:, None],
        fin["lat"].to_numpy(),
        fin["lng"].to_numpy(),
    )
    cells["competitors"] = (fd <= COMPETITION_KM).sum(axis=1)
    # Nearest financial point of any institution: OSM banks/ATMs plus Caja Trujillo's own
    # branches (OSM misses most of them).
    all_fin = osm[osm["kind"] == "financial"]
    ad = _haversine_km(
        cells["lat"].to_numpy()[:, None],
        cells["lng"].to_numpy()[:, None],
        np.concatenate([all_fin["lat"].to_numpy(), blat]),
        np.concatenate([all_fin["lng"].to_numpy(), blng]),
    )
    cells["financial_km"] = ad.min(axis=1)
    cells["financial_access"] = financial_access(ad)

    # District attributes and model features.
    attrs = province.set_index("ubigeo")[["district", "income_per_capita", "years_of_education"]]
    for child, parent in NEW_DISTRICT_PARENT.items():  # no indicators yet: inherit them
        if child in attrs.index and parent in attrs.index:
            attrs.loc[child, ["income_per_capita", "years_of_education"]] = attrs.loc[
                parent, ["income_per_capita", "years_of_education"]
            ]
    cells = cells.join(attrs, on="ubigeo")
    cells["log_population_density"] = np.log1p(cells["population"] / cells["area_km2"])
    if located is not None:
        cells["taxpayers"] = spread_by_location(cells, located, resolution)
    cells["taxpayers_per_1000"] = cells["taxpayers"] * 1000 / cells["population"]
    cells["businesses"] = (cells["taxpayers"] + cells["osm_businesses"]).round()
    return cells.reset_index(drop=True)


def spread_by_location(
    cells: pd.DataFrame, located: pd.DataFrame, resolution: int = 8
) -> pd.Series:
    """District taxpayers per cell, spread by where businesses really are.

    Each district keeps its total (`cells.taxpayers`, already spread by buildings). The share
    of its businesses we could place goes to the cells where they were placed; the rest keeps
    the building-based split. A business placed only at its urbanización's centre is shared
    with the neighbouring cells, so one centre does not pile a whole neighbourhood in a cell.
    """
    known = set(cells["h3"])
    placed = located.dropna(subset=["lat", "lng"])
    placed = placed.assign(h3=_to_cell(placed, resolution)) if len(placed) else placed
    placed = placed[placed["h3"].isin(known)] if len(placed) else placed
    coverage = (placed.groupby("ubigeo").size() / located.groupby("ubigeo").size()).reindex(
        cells["ubigeo"].unique(), fill_value=0.0
    )

    weights: dict[str, float] = {}
    for cell, level in placed[["h3", "geocode_level"]].itertuples(index=False):
        if level == "urbanizacion":
            ring = [c for c in h3.grid_disk(cell, 1) if c in known]
            for c in ring:
                weights[c] = weights.get(c, 0.0) + 1 / len(ring)
        else:
            weights[cell] = weights.get(cell, 0.0) + 1.0

    by_place = cells["h3"].map(weights).fillna(0.0)
    total = cells.groupby("ubigeo")["taxpayers"].transform("sum")
    by_buildings = (cells["taxpayers"] / total.replace(0, np.nan)).fillna(0.0)
    by_place = (
        by_place / by_place.groupby(cells["ubigeo"]).transform("sum").replace(0, np.nan)
    ).fillna(0.0)
    share = cells["ubigeo"].map(coverage).fillna(0.0)
    # A district with no placed business keeps the building split entirely.
    share = share.where(by_place.groupby(cells["ubigeo"]).transform("sum") > 0, 0.0)
    return total * (share * by_place + (1 - share) * by_buildings)
