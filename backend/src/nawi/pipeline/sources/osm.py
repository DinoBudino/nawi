"""OpenStreetMap: businesses and financial points (banks, ATMs) around Trujillo.

ODbL, attribution required. Queried through an Overpass mirror (the main instance often
times out from Peru), as of a fixed date (`Settings.osm_date`) so that every computer gets
the same points. OSM is sparse in Trujillo (~3,000 businesses), so it complements the
SUNAT and building counts rather than replacing them.
"""

import json
import logging
import urllib.parse
import urllib.request

import pandas as pd

from nawi.geo.grid import TRUJILLO_BBOX
from nawi.pipeline.base import PipelineContext, Source, StepResult

log = logging.getLogger(__name__)

OVERPASS = "https://maps.mail.ru/osm/tools/overpass/api/interpreter"
OUTPUT = "osm_points_trujillo.parquet"
QUERIES = {
    "financial_points.json": '(nwr["amenity"~"^(bank|atm|bureau_de_change)$"]{bbox};);',
    "businesses.json": (
        '(nwr["shop"]{bbox};nwr["amenity"="marketplace"]{bbox};'
        'nwr["craft"]{bbox};nwr["office"]{bbox};);'
    ),
    # Neighbourhood names, used to give each cell a readable name.
    "places.json": (
        '(node["place"]{bbox};);'  # filtered to neighbourhood-like places in Python
    ),
}
KINDS = {
    "financial_points.json": "financial",
    "businesses.json": "business",
    "places.json": "place",
}


def _bbox() -> str:
    south, west, north, east = TRUJILLO_BBOX
    return f"({south},{west},{north},{east})"


def _fetch(body: str, path, date: str) -> None:
    """Download the points as they were at `date`, so every computer gets the same data."""
    query = f'[out:json][timeout:600][date:"{date}"];{body.format(bbox=_bbox())}out center tags;'
    data = urllib.parse.urlencode({"data": query}).encode()
    request = urllib.request.Request(OVERPASS, data=data, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=650) as response:
        path.write_bytes(response.read())


def read_points(path, kind: str) -> pd.DataFrame:
    rows = []
    for e in json.loads(path.read_text(encoding="utf-8"))["elements"]:
        lat = e.get("lat", e.get("center", {}).get("lat"))
        lng = e.get("lon", e.get("center", {}).get("lon"))
        if lat is None or lng is None:
            continue
        tags = e.get("tags", {})
        label = " ".join(tags.get(k, "") for k in ("name", "operator", "brand")).strip()
        rows.append(
            {
                "kind": kind,
                "category": tags.get("amenity")
                or tags.get("shop")
                or tags.get("craft")
                or tags.get("office")
                or tags.get("place")
                or "",
                "name": label,
                "lat": lat,
                "lng": lng,
            }
        )
    return pd.DataFrame(rows, columns=["kind", "category", "name", "lat", "lng"])


class OsmSource(Source):
    name = "osm"
    title = "OpenStreetMap · businesses and financial points"
    license = "ODbL"
    raw_inputs = tuple(f"data/raw/osm/{name}" for name in QUERIES)
    raw_tables = (f"data/processed/{OUTPUT}",)
    core_tables = ("analytics.cell_features (businesses, competitors)",)

    def extract(self, ctx: PipelineContext) -> StepResult:
        folder = ctx.raw_dir / "osm"
        folder.mkdir(parents=True, exist_ok=True)
        frames = []
        for name, body in QUERIES.items():
            path = folder / name
            if not path.exists():
                log.info("querying Overpass for %s as of %s", name, ctx.settings.osm_date)
                _fetch(body, path, ctx.settings.osm_date)
            frames.append(read_points(path, KINDS[name]))
        points = pd.concat(frames, ignore_index=True)
        if ctx.dry_run:
            return self.done("extract", len(points), "dry run: nothing written")
        ctx.processed_dir.mkdir(parents=True, exist_ok=True)
        points.to_parquet(ctx.processed_dir / OUTPUT, index=False)
        counts = points["kind"].value_counts().to_dict()
        return self.done("extract", len(points), f"{counts}")

    def transform(self, ctx: PipelineContext) -> StepResult:
        return self.pending("transform", "points per cell are counted in the features step")
