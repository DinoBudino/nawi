"""Features per H3 cell of Trujillo (see `nawi.modeling.cells`) and Caja Trujillo branches."""

from nawi.modeling.cells import build_cells
from nawi.modeling.store import CELLS_FILE, load_inputs, write_branches, write_cells
from nawi.pipeline.base import PipelineContext, Stage, Step, StepResult


class BuildFeaturesStep(Step):
    name = "build_features"
    stage = Stage.FEATURES
    summary = "Population, buildings, businesses, access and competition per cell"
    inputs = (
        "data/processed/districts.parquet",
        "data/processed/meta_population_trujillo.parquet",
        "data/processed/open_buildings_trujillo.parquet",
        "data/processed/osm_points_trujillo.parquet",
        "data/processed/sunat_taxpayers_by_district.parquet",
    )
    outputs = (
        "core.cells",
        "core.branches",
        "analytics.cell_features",
        f"data/processed/{CELLS_FILE}",
    )
    depends_on = (
        "census.extract",
        "meta_population.extract",
        "open_buildings.extract",
        "osm.extract",
        "sunat.extract",
        "sunat_businesses.extract",
    )

    def run(self, ctx: PipelineContext) -> StepResult:
        data = load_inputs(ctx.processed_dir)
        cells = build_cells(
            data["districts"],
            data["meta"],
            data["buildings"],
            data["osm"],
            data["taxpayers"],
            resolution=ctx.settings.h3_resolution,
            located=data["located"],
        )
        if ctx.dry_run:
            return self.done(len(cells), "dry run: nothing written")
        cells.to_parquet(ctx.processed_dir / CELLS_FILE, index=False)
        write_cells(ctx.engine, cells)
        branches = write_branches(ctx.engine)
        return self.done(
            len(cells), f"{cells['population'].sum():,.0f} people; {branches} branches"
        )


class TravelTimeStep(Step):
    name = "travel_time"
    stage = Stage.FEATURES
    summary = "Minutes from each cell to the nearest branch (straight line; OSRM as extra)"
    inputs = ("core.cells", "core.branches")
    outputs = ("analytics.cell_features (minutes_to_branch)",)
    depends_on = ("build_features",)

    def run(self, ctx: PipelineContext) -> StepResult:
        return self.pending(
            "minutes are estimated in build_features (straight line x 1.35 at 20 km/h); "
            "swap in OSRM road times here when available"
        )
