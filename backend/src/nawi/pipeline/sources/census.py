"""Districts of Peru: INEI 2025 boundaries, population and human-development indicators.

Source: UNDP Peru (PNUD) hosted layers built on INEI district boundaries (1,891 districts,
with ubigeo). They carry the 2024 population estimate and the components of the district
human development index (per-capita household income, years of education…) and the State
presence index (IDE).

Population comes from the INEI Censos Nacionales 2025 (people counted per district, from
the census results platform's API), scaled up by the national omission rate so it matches
INEI's total population (34,157,732 = 32,706,028 counted + 1,451,704 estimated omitted).
Districts missing from the census keep the 2024 UNDP/INEI estimate.
"""

import json
import logging
import urllib.parse
import urllib.request

import geopandas as gpd
import pandas as pd

from nawi.pipeline.base import PipelineContext, Source, StepResult

log = logging.getLogger(__name__)

BASE = "https://geosmarthosting.undp.org/arcgis/rest/services/Hosted"
IDE_LAYER = "Distritos_INEI_2025_IDE_2024"  # boundaries + population 2024 + IDE
IDH_LAYER = "Distritos_INEI_2025_IDH_2017_2024"  # human development components
IDE_FILE = "undp_ide_2024.geojson"
IDH_FILE = "undp_idh_2017_2024.json"
OUTPUT = "districts.parquet"
CENSUS_URL = "https://censos2025.inei.gob.pe/api/v1/resultados/cuadro-interactivo"
CENSUS_QUERY = {
    "idTema": 974,  # population by sex
    "labelAmbito": "DISTRITO",
    "nombreIndicador": "Sexo",
    "tipoFiltro": "DESGLOSE_JERARQUICO",
    "idAmbito": 9,
}
CENSUS_FILE = "censo2025_sexo_distrito.json"
CENSUS_TOTAL = 34_157_732  # INEI: counted + estimated omitted
CENSUS_COUNTED = 32_706_028
EQUAL_AREA = "EPSG:6933"  # for areas in km²


def _download(layer: str, path, geometry: bool) -> None:
    params = {
        "where": "1=1",
        "outFields": "*",
        "returnGeometry": str(geometry).lower(),
        "outSR": "4326",
        "f": "geojson" if geometry else "json",
    }
    if geometry:  # simplify: ~50 m tolerance is plenty for district polygons
        params |= {"geometryPrecision": "5", "maxAllowableOffset": "0.0005"}
    url = f"{BASE}/{layer}/FeatureServer/0/query?{urllib.parse.urlencode(params)}"
    log.info("downloading %s", layer)
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=300) as response:
        path.write_bytes(response.read())


def _download_census(path) -> None:
    log.info("querying %s", CENSUS_URL)
    request = urllib.request.Request(
        CENSUS_URL,
        data=json.dumps(CENSUS_QUERY).encode(),
        headers={"User-Agent": "Mozilla/5.0", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=300) as response:
        path.write_bytes(response.read())


def load_census(path) -> pd.Series:
    """Population 2025 per ubigeo (counted, scaled by the national omission rate)."""
    data = json.loads(path.read_text(encoding="utf-8"))["data"]
    total_col = next(
        c["columna"] for c in data["columnasRenderizado"] if c["nombCuadro"] == "Total"
    )
    counted = {
        str(r["ubigeo"]): int(str(r[total_col]).replace(" ", "").replace(",", "") or 0)
        for r in data["data"]
        if len(str(r.get("ubigeo", ""))) == 6 and not r.get("es_total_nacional")
    }
    return pd.Series(counted, name="census_2025") * (CENSUS_TOTAL / CENSUS_COUNTED)


def load_districts(ide_path, idh_path, census_path=None) -> gpd.GeoDataFrame:
    """One row per district: names, population, development indicators and area."""
    ide = gpd.read_file(ide_path)
    idh = pd.DataFrame(
        [f["attributes"] for f in json.loads(idh_path.read_text(encoding="utf-8"))["features"]]
    )
    districts = ide.merge(
        idh[["ubigeo", "irpc_24", "aedu_24", "idh_24", "evn_24"]], on="ubigeo", how="left"
    )
    districts = districts.rename(
        columns={
            "departamen": "department",
            "provincia": "province",
            "distrito": "district",
            "pob_2024": "population",
            "irpc_24": "income_per_capita",
            "aedu_24": "years_of_education",
            "idh_24": "human_development",
            "evn_24": "life_expectancy",
            "ide_24": "state_presence",
        }
    )
    districts["population_2024"] = districts["population"]
    if census_path is not None:
        census = load_census(census_path)
        districts["population"] = (
            districts["ubigeo"].map(census).fillna(districts["population_2024"]).round()
        )
    districts["area_km2"] = districts.to_crs(EQUAL_AREA).area / 1e6
    keep = [
        "ubigeo",
        "department",
        "province",
        "district",
        "population",
        "population_2024",
        "income_per_capita",
        "years_of_education",
        "human_development",
        "life_expectancy",
        "state_presence",
        "area_km2",
        "geometry",
    ]
    return districts[keep].sort_values("ubigeo", ignore_index=True)


class CensusSource(Source):
    name = "census"
    title = "Districts · INEI Censo 2025 population, boundaries and development (UNDP)"
    license = "UNDP Peru / INEI public data"
    raw_inputs = (f"data/raw/districts/{IDE_FILE}", f"data/raw/districts/{IDH_FILE}")
    raw_tables = (f"data/processed/{OUTPUT}",)
    core_tables = ("core.cells (district)",)

    def extract(self, ctx: PipelineContext) -> StepResult:
        folder = ctx.raw_dir / "districts"
        folder.mkdir(parents=True, exist_ok=True)
        ide_path, idh_path = folder / IDE_FILE, folder / IDH_FILE
        if not ide_path.exists():
            _download(IDE_LAYER, ide_path, geometry=True)
        if not idh_path.exists():
            _download(IDH_LAYER, idh_path, geometry=False)
        census_path = ctx.raw_dir / "census" / CENSUS_FILE
        if not census_path.exists():
            census_path.parent.mkdir(parents=True, exist_ok=True)
            _download_census(census_path)
        districts = load_districts(ide_path, idh_path, census_path)
        if ctx.dry_run:
            return self.done("extract", len(districts), "dry run: nothing written")
        ctx.processed_dir.mkdir(parents=True, exist_ok=True)
        districts.to_parquet(ctx.processed_dir / OUTPUT, index=False)
        missing = int((districts["population"] <= 0).sum())
        return self.done(
            "extract", len(districts), f"{missing} districts without a population estimate"
        )

    def transform(self, ctx: PipelineContext) -> StepResult:
        return self.pending("transform", "assign each H3 cell to its district (features step)")
