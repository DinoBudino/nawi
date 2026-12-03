"""SUNAT · taxpayer registry (padrón reducido del RUC).

The registry (~400 MB zipped, updated daily) has no coordinates and no economic activity;
only about 15 % of its rows carry a district code (ubigeo). We count active taxpayers per
district: a proxy for formal businesses that feeds the demand model and is spread over the
H3 cells of each district in the features step.
"""

import io
import logging
import urllib.request
import zipfile

import pandas as pd

from nawi.pipeline.base import PipelineContext, Source, StepResult

log = logging.getLogger(__name__)

URL = "https://www.sunat.gob.pe/descargaPRR/padron_reducido_ruc.zip"
ZIP_NAME = "padron_reducido_ruc.zip"
OUTPUT = "sunat_taxpayers_by_district.parquet"


def count_by_district(zip_path) -> pd.DataFrame:
    """Taxpayers per ubigeo, total and active, streamed so memory stays low."""
    totals: dict[str, list[int]] = {}
    with zipfile.ZipFile(zip_path) as archive:
        name = archive.namelist()[0]
        with archive.open(name) as raw:
            lines = io.TextIOWrapper(raw, encoding="latin-1")
            next(lines)  # header: RUC|NOMBRE|ESTADO|CONDICIÓN|UBIGEO|…
            for line in lines:
                parts = line.split("|", 5)
                if len(parts) < 5:
                    continue
                ubigeo = parts[4].strip()
                if len(ubigeo) != 6 or not ubigeo.isdigit():
                    continue
                row = totals.setdefault(ubigeo, [0, 0])
                row[0] += 1
                row[1] += parts[2].strip() == "ACTIVO"
    return pd.DataFrame(
        [(u, t, a) for u, (t, a) in totals.items()],
        columns=["ubigeo", "taxpayers", "active_taxpayers"],
    ).sort_values("ubigeo", ignore_index=True)


class SunatSource(Source):
    name = "sunat"
    title = "SUNAT · taxpayer registry (padrón RUC)"
    license = "SUNAT public registry"
    raw_inputs = (f"data/raw/sunat/{ZIP_NAME}",)
    raw_tables = (f"data/processed/{OUTPUT}",)
    core_tables = ("analytics.cell_features (businesses, via district → cell reallocation)",)

    def extract(self, ctx: PipelineContext) -> StepResult:
        path = ctx.raw_dir / "sunat" / ZIP_NAME
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            log.info("downloading %s (~400 MB)", URL)
            request = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(request, timeout=600) as response:
                path.write_bytes(response.read())
        counts = count_by_district(path)
        if ctx.dry_run:
            return self.done("extract", len(counts), "dry run: nothing written")
        ctx.processed_dir.mkdir(parents=True, exist_ok=True)
        counts.to_parquet(ctx.processed_dir / OUTPUT, index=False)
        return self.done(
            "extract",
            len(counts),
            f"{counts['active_taxpayers'].sum():,} active taxpayers with a district code",
        )

    def transform(self, ctx: PipelineContext) -> StepResult:
        return self.pending(
            "transform", "spread district counts over cells (done in the features step)"
        )
