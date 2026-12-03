"""The PostGIS repository reads what the model will write (one fake prediction here)."""

import pytest
from sqlalchemy import delete, insert, select, text

from nawi.db import get_engine
from nawi.db.models import Cell, CellFeatures, ModelRun, Prediction
from nawi.pipeline.base import PipelineContext
from nawi.pipeline.registry import select as select_steps
from nawi.pipeline.runner import run_steps
from nawi.repositories.postgis import PostgisZoneRepository
from nawi.schemas import ZoneFilters
from nawi.services.zones import get_zone, list_zones

pytestmark = pytest.mark.db


@pytest.fixture
def fake_run():
    engine = get_engine()
    run_steps(select_steps(only=["grid"]), PipelineContext())
    with engine.begin() as conn:
        # A grid cell the pipeline left without features, so real model output is untouched.
        h3 = conn.scalar(select(Cell.h3).where(Cell.h3.not_in(select(CellFeatures.h3))).limit(1))
        conn.execute(text("UPDATE core.cells SET name = 'Test zone' WHERE h3 = :h3"), {"h3": h3})
        run_id = conn.execute(
            insert(ModelRun).values(version="test").returning(ModelRun.id)
        ).scalar_one()
        conn.execute(
            insert(CellFeatures).values(h3=h3, minutes_to_branch=9, competitors=1, population=5000)
        )
        conn.execute(
            insert(Prediction).values(
                run_id=run_id,
                h3=h3,
                potential_p10=80,
                potential_p50=100,
                potential_p90=130,
                served=40,
                gap=60,
                annual_margin=40_000,
                is_profitable=True,
                growth_score=0.7,
                inclusion_score=0.5,
                shap={"population_density": 0.2, "delinquency_rate": -0.05},
            )
        )
    yield h3
    with engine.begin() as conn:
        conn.execute(delete(ModelRun).where(ModelRun.id == run_id))  # cascades to predictions
        conn.execute(delete(CellFeatures).where(CellFeatures.h3 == h3))
        conn.execute(text("UPDATE core.cells SET name = NULL WHERE h3 = :h3"), {"h3": h3})


def test_postgis_repository_reads_model_output(fake_run):
    repo = PostgisZoneRepository(get_engine())
    assert repo.source == "database"

    zones = list_zones(repo, ZoneFilters()).zones
    assert [z.h3 for z in zones] == [fake_run]
    assert zones[0].name == "Test zone"
    assert zones[0].minutes_to_branch == 9
    assert zones[0].served == 40

    detail = get_zone(repo, fake_run, 0.4)
    assert detail is not None
    assert {d.feature for d in detail.drivers} == {"population_density", "delinquency_rate"}
