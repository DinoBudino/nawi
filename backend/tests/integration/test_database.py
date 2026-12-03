"""Run against the local PostGIS (`docker compose … up -d` and `uv run nawi db upgrade`)."""

import pytest
from sqlalchemy import text

from nawi.db import get_engine
from nawi.pipeline.base import PipelineContext, Status
from nawi.pipeline.registry import select
from nawi.pipeline.runner import run_steps

pytestmark = pytest.mark.db


def test_schemas_exist():
    with get_engine().connect() as conn:
        found = set(
            conn.scalars(
                text(
                    "SELECT schema_name FROM information_schema.schemata "
                    "WHERE schema_name IN ('raw', 'core', 'analytics', 'app')"
                )
            )
        )
    assert found == {"raw", "core", "analytics", "app"}


def test_grid_step_is_idempotent():
    ctx = PipelineContext()
    count = text("SELECT count(*) FROM core.cells")
    first = run_steps(select(only=["grid"]), ctx)[0]
    with get_engine().connect() as conn:
        after_first = conn.scalar(count)
    second = run_steps(select(only=["grid"]), ctx)[0]
    assert first.status is second.status is Status.DONE
    assert second.detail.startswith("0 new")
    with get_engine().connect() as conn:
        # build_features may add populated cells beyond the outline, so compare runs.
        assert conn.scalar(count) == after_first >= second.rows
