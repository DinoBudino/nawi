"""SUNAT · active businesses of Trujillo province with a written address, placed with OSM.

Reads the same padrón as `sunat.py`, keeps active taxpayers with ubigeo 1301*, and places
each one with OpenStreetMap streets and neighbourhoods (see `nawi.geocode.addresses`).
This costs nothing: it runs locally on files already downloaded. The optional Google
fallback lives in `nawi.geocode.google` and runs only from `nawi businesses locate`.
"""

from __future__ import annotations

import io
import json
import logging
import zipfile
from collections import defaultdict
from pathlib import Path

import pandas as pd

from nawi.geocode.addresses import (
    Located,
    add_manual_zones,
    build_index,
    business_key,
    fuzzy_doors,
    infer_zones,
    infer_zones_from_landmarks,
    landmark_points,
    locate,
    street_key,
    to_lnglat,
    zone_key,
)
from nawi.pipeline.base import PipelineContext, Source, StepResult
from nawi.pipeline.sources.sunat import ZIP_NAME

log = logging.getLogger(__name__)

PROVINCE = "1301"
OUTPUT = "sunat_businesses_trujillo.parquet"
REPORT = "sunat_businesses_coverage.json"
DISTRICTS_FILE = "districts/undp_ide_2024.geojson"
OSM_FILES = ("osm/streets.json", "osm/areas.json", "osm/businesses.json")
LANDMARKS_FILE = "osm/landmarks.json"
# Named schools, markets, parks… (Overpass, same date as the other OSM files):
LANDMARKS_QUERY = (
    '(nwr["amenity"~"^(school|kindergarten|marketplace|place_of_worship|community_centre|'
    'police|clinic|doctors|hospital|bus_station|townhall|social_facility|library|college)$"]'
    '["name"]{bbox};nwr["leisure"~"^(park|pitch|sports_centre|stadium|playground)$"]["name"]'
    '{bbox};nwr["landuse"]["name"]{bbox};nwr["place"]["name"]{bbox};);'
)
MANUAL_ZONES = Path(__file__).resolve().parents[2] / "geocode" / "urbanizaciones_manual.csv"
EMPTY = {"", "-", "--", "---", "----"}
COLUMNS = [
    "ruc", "name", "ubigeo", "street_type", "street", "zone_type", "zone", "number",
    "interior", "lot", "apartment", "block", "km",
]  # fmt: skip


def _clean(value: str) -> str:
    value = value.strip()
    return "" if value in EMPTY else value


def read_registry(zip_path: Path, province: str = PROVINCE) -> pd.DataFrame:
    """Active taxpayers of the province with their written address, streamed."""
    rows = []
    with zipfile.ZipFile(zip_path) as archive, archive.open(archive.namelist()[0]) as raw:
        lines = io.TextIOWrapper(raw, encoding="latin-1")
        next(lines)  # RUC|NOMBRE|ESTADO|CONDICIÓN|UBIGEO|TIPO VÍA|NOMBRE VÍA|CÓD. ZONA|TIPO ZONA|…
        for line in lines:
            parts = line.rstrip("\n").split("|")
            if len(parts) < 15 or not parts[4].startswith(province) or parts[2] != "ACTIVO":
                continue
            rows.append(
                [parts[0].strip(), " ".join(parts[1].split()), parts[4].strip()]
                + [_clean(p) for p in parts[5:15]]
            )
    return pd.DataFrame(rows, columns=COLUMNS)


def written_address(row) -> str:
    """'AV. TEODORO VALCARCEL 775 URB. PRIMAVERA ET. 2' (with Mz/Lt when there is no number)."""
    parts = []
    if row["street"] and not row["street"].upper().startswith("MZ"):
        parts.append(" ".join(p for p in (row["street_type"], row["street"]) if p))
    elif row["street"]:
        parts.append(row["street"])
    if row["number"]:
        parts.append(f"N.º {row['number']}")
    if row["interior"]:
        parts.append(f"Int. {row['interior']}")
    if row["block"]:
        parts.append(f"Mz. {row['block']}")
    if row["lot"]:
        parts.append(f"Lt. {row['lot']}")
    if row["km"]:
        parts.append(f"Km {row['km']}")
    if row["zone"]:
        zone_type = "" if row["zone_type"] in ("OTR.", "") else row["zone_type"]
        parts.append(" ".join(p for p in (zone_type, row["zone"]) if p))
    return " ".join(parts)


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def locate_registry(registry: pd.DataFrame, raw_dir: Path) -> pd.DataFrame:
    """Add address, street/zone keys, level, lat and lng to every business."""
    districts = _read_json(raw_dir / DISTRICTS_FILE)
    index = build_index(districts, *(_read_json(raw_dir / name) for name in OSM_FILES))
    names = {
        str(f["properties"]["ubigeo"]): str(f["properties"]["distrito"]).title()
        for f in districts["features"]
        if str(f["properties"].get("ubigeo", "")).startswith(PROVINCE)
    }
    df = registry.copy()
    df["district"] = df["ubigeo"].map(names).fillna("")
    df["street_key"] = ["" if s.upper().startswith("MZ") else street_key(s) for s in df["street"]]
    df["zone_key"] = [zone_key(z) for z in df["zone"]]
    zone_streets: dict[tuple[str, str], set[str]] = defaultdict(set)
    for ubigeo, zone, street in df[["ubigeo", "zone_key", "street_key"]].itertuples(index=False):
        if zone and street:
            zone_streets[(ubigeo, zone)].add(street)
    manual = add_manual_zones(index, read_manual_zones())
    inferred = infer_zones(index, zone_streets)
    by_landmark = 0
    if (raw_dir / LANDMARKS_FILE).exists():
        keys = dict.fromkeys(zip(df["ubigeo"], df["zone_key"], strict=True))
        by_landmark = infer_zones_from_landmarks(
            index, keys, landmark_points(_read_json(raw_dir / LANDMARKS_FILE))
        )
    log.info("urbanizaciones: %d placed by hand, %d inferred from streets, %d from landmarks",
             manual, inferred, by_landmark)  # fmt: skip

    located = [
        locate(index, u, s, z, n)
        for u, s, z, n in df[["ubigeo", "street_key", "zone_key", "name"]].itertuples(index=False)
    ]
    approximate = {"calle_urbanizacion", "calle", "urbanizacion"}
    doors = fuzzy_doors(
        index,
        [
            (business_key(n), *((p.lng, p.lat) if p.level in approximate else (None, None)))
            for n, p in zip(df["name"], located, strict=True)
        ],
    )
    for i, door in doors.items():
        lng, lat = to_lnglat(door.x, door.y)
        located[i] = Located("puerta_osm", round(lng, 6), round(lat, 6))
    log.info("negocios en la puerta de una tienda OSM con nombre parecido: %d", len(doors))
    df["address"] = [written_address(r) for _, r in df.iterrows()]
    df["geocode_level"] = [p.level for p in located]
    df["lat"] = [p.lat for p in located]
    df["lng"] = [p.lng for p in located]
    df["is_natural_person"] = df["ruc"].str.startswith("10")
    return df


def read_manual_zones(path: Path = MANUAL_ZONES) -> list[dict]:
    """Rows of the hand-placed urbanizaciones table that already have a point."""
    if not path.exists():
        return []
    table = pd.read_csv(path, dtype={"ubigeo": str})
    return table.dropna(subset=["lat", "lng"]).to_dict("records")


def coverage(df: pd.DataFrame) -> dict:
    counts = df["geocode_level"].value_counts().to_dict()
    total = len(df)
    return {
        "total": total,
        "by_level": {k: int(v) for k, v in counts.items()},
        "located_share": round(1 - counts.get("sin_ubicar", 0) / total, 4) if total else 0.0,
    }


class SunatBusinessesSource(Source):
    name = "sunat_businesses"
    title = "SUNAT · businesses of Trujillo with address, placed with OSM"
    license = "SUNAT public registry; OSM ODbL"
    raw_inputs = (f"data/raw/sunat/{ZIP_NAME}", DISTRICTS_FILE, *OSM_FILES)
    raw_tables = (f"data/processed/{OUTPUT}",)
    core_tables = ("core.business_registry",)

    def extract(self, ctx: PipelineContext) -> StepResult:
        missing = [p for p in (f"sunat/{ZIP_NAME}", DISTRICTS_FILE, *OSM_FILES)
                   if not (ctx.raw_dir / p).exists()]  # fmt: skip
        if missing:
            return self.pending("extract", f"missing raw files: {', '.join(missing)}")
        registry = read_registry(ctx.raw_dir / "sunat" / ZIP_NAME)
        df = locate_registry(registry, ctx.raw_dir)
        report = coverage(df)
        if ctx.dry_run:
            return self.done("extract", len(df), f"dry run: {report['by_level']}")
        ctx.processed_dir.mkdir(parents=True, exist_ok=True)
        df.to_parquet(ctx.processed_dir / OUTPUT, index=False)
        (ctx.processed_dir / REPORT).write_text(json.dumps(report, indent=2), encoding="utf-8")
        return self.done("extract", len(df), f"{report['by_level']}")

    def transform(self, ctx: PipelineContext) -> StepResult:
        from nawi.geocode.store import load_registry

        path = ctx.processed_dir / OUTPUT
        if not path.exists():
            return self.pending("transform", "run the extract step first")
        if ctx.dry_run:
            return self.done("transform", 0, "dry run: nothing written")
        rows = load_registry(ctx.engine, pd.read_parquet(path))
        return self.done("transform", rows, "core.business_registry")
