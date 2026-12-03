"""Load the H3 grid into `core.cells`. Geometry only, so it is safe to run anywhere."""

from geoalchemy2.shape import from_shape
from sqlalchemy.dialects.postgresql import insert

from nawi.db.models import Cell
from nawi.geo.grid import cells, to_centroid, to_polygon
from nawi.pipeline.base import PipelineContext, Stage, Step, StepResult


class GridStep(Step):
    name = "grid"
    stage = Stage.CORE
    summary = "H3 grid of Trujillo metropolitan area"
    outputs = ("core.cells",)

    def run(self, ctx: PipelineContext) -> StepResult:
        resolution = ctx.settings.h3_resolution
        rows = [
            {
                "h3": cell,
                "resolution": resolution,
                "geom": from_shape(to_polygon(cell), srid=4326),
                "centroid": from_shape(to_centroid(cell), srid=4326),
            }
            for cell in cells(resolution)
        ]
        if ctx.dry_run:
            return self.done(len(rows), "dry run: nothing written")
        stmt = (
            insert(Cell)
            .values(rows)
            .on_conflict_do_nothing(index_elements=[Cell.h3])
            .returning(Cell.h3)
        )
        with ctx.engine.begin() as conn:
            inserted = len(conn.execute(stmt).all())
        return self.done(len(rows), f"{inserted} new, {len(rows) - inserted} already present")
