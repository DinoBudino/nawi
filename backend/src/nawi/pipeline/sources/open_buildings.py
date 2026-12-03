"""Google Open Buildings v3: building footprints detected from satellite imagery.

CC BY 4.0. Trujillo falls in S2 tile `91b` (~490 MB gzipped CSV). We stream it and keep the
centroid and area of buildings inside the Trujillo box with confidence ≥ 0.7, which the
features step counts per H3 cell.
"""

import logging
import urllib.request

import pandas as pd

from nawi.geo.grid import in_bbox
from nawi.pipeline.base import PipelineContext, Source, StepResult

log = logging.getLogger(__name__)

TILE = "91b"
URL = f"https://storage.googleapis.com/open-buildings-data/v3/polygons_s2_level_4_gzip/{TILE}_buildings.csv.gz"
MIN_CONFIDENCE = 0.7
OUTPUT = "open_buildings_trujillo.parquet"


def read_buildings(path) -> pd.DataFrame:
    """Buildings inside the Trujillo box: lat, lng, area_m2."""
    chunks = []
    columns = ["latitude", "longitude", "area_in_meters", "confidence"]
    for chunk in pd.read_csv(path, usecols=columns, chunksize=1_000_000):
        keep = in_bbox(chunk["latitude"], chunk["longitude"]) & (
            chunk["confidence"] >= MIN_CONFIDENCE
        )
        chunks.append(chunk[keep])
    out = pd.concat(chunks, ignore_index=True)
    return out.rename(columns={"latitude": "lat", "longitude": "lng", "area_in_meters": "area_m2"})[
        ["lat", "lng", "area_m2"]
    ]


class OpenBuildingsSource(Source):
    name = "open_buildings"
    title = "Google Open Buildings · building footprints"
    license = "CC BY 4.0"
    raw_inputs = (f"data/raw/open_buildings/{TILE}_buildings.csv.gz",)
    raw_tables = (f"data/processed/{OUTPUT}",)
    core_tables = ("analytics.cell_features (buildings)",)

    def extract(self, ctx: PipelineContext) -> StepResult:
        path = ctx.raw_dir / "open_buildings" / f"{TILE}_buildings.csv.gz"
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            log.info("downloading %s (~490 MB)", URL)
            request = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(request, timeout=1800) as response:
                path.write_bytes(response.read())
        buildings = read_buildings(path)
        if ctx.dry_run:
            return self.done("extract", len(buildings), "dry run: nothing written")
        ctx.processed_dir.mkdir(parents=True, exist_ok=True)
        buildings.to_parquet(ctx.processed_dir / OUTPUT, index=False)
        return self.done(
            "extract", len(buildings), f"buildings with confidence >= {MIN_CONFIDENCE}"
        )

    def transform(self, ctx: PipelineContext) -> StepResult:
        return self.pending("transform", "buildings per cell are counted in the features step")
