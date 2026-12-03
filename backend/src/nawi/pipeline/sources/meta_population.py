"""Meta (Data for Good) high-resolution population density: one point every ~30 m.

Downloaded from HDX (CC BY 4.0, 2020 estimate). Only points inside the Trujillo bounding
box are kept; the features step adds them up per H3 cell and rescales them to the
district population.
"""

import logging
import urllib.request
import zipfile

import pandas as pd

from nawi.geo.grid import in_bbox
from nawi.pipeline.base import PipelineContext, Source, StepResult

log = logging.getLogger(__name__)

URL = (
    "https://data.humdata.org/dataset/4e74db39-87f1-4383-9255-eaf8ebceb0c9/resource/"
    "317f1c39-8417-4bde-a076-99bd37feefce/download/per_general_2020_csv.zip"
)
ZIP_NAME = "per_general_2020_csv.zip"
OUTPUT = "meta_population_trujillo.parquet"


def read_points(zip_path) -> pd.DataFrame:
    """Population points inside the Trujillo box: lat, lng, population."""
    with zipfile.ZipFile(zip_path) as archive:
        name = next(n for n in archive.namelist() if n.endswith(".csv"))
        chunks = []
        with archive.open(name) as raw:
            for chunk in pd.read_csv(raw, chunksize=1_000_000):
                chunk.columns = ["lng", "lat", "population"]
                chunks.append(chunk[in_bbox(chunk["lat"], chunk["lng"])])
    return pd.concat(chunks, ignore_index=True)[["lat", "lng", "population"]]


class MetaPopulationSource(Source):
    name = "meta_population"
    title = "Meta High Resolution Population Density (30 m)"
    license = "CC BY 4.0"
    raw_inputs = (f"data/raw/meta_population/{ZIP_NAME}",)
    raw_tables = (f"data/processed/{OUTPUT}",)
    core_tables = ("analytics.cell_features (population)",)

    def extract(self, ctx: PipelineContext) -> StepResult:
        path = ctx.raw_dir / "meta_population" / ZIP_NAME
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            log.info("downloading %s", URL)
            request = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(request, timeout=600) as response:
                path.write_bytes(response.read())
        points = read_points(path)
        if ctx.dry_run:
            return self.done("extract", len(points), "dry run: nothing written")
        ctx.processed_dir.mkdir(parents=True, exist_ok=True)
        points.to_parquet(ctx.processed_dir / OUTPUT, index=False)
        return self.done(
            "extract", len(points), f"{points['population'].sum():,.0f} people in the box"
        )

    def transform(self, ctx: PipelineContext) -> StepResult:
        return self.pending("transform", "population per cell is computed in the features step")
