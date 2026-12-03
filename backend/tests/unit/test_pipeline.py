import pytest

from nawi.pipeline.base import PipelineContext, Stage, Status
from nawi.pipeline.registry import SOURCES, STEPS, select
from nawi.pipeline.runner import run_steps


def test_step_names_are_unique():
    names = [s.name for s in STEPS]
    assert len(names) == len(set(names))


def test_dependencies_run_earlier():
    order = {s.name: i for i, s in enumerate(STEPS)}
    for step in STEPS:
        for dep in step.depends_on:
            assert order[dep] < order[step.name], f"{step.name} runs before {dep}"


def test_stages_are_in_order():
    stages = list(Stage)
    positions = [stages.index(s.stage) for s in STEPS]
    assert positions == sorted(positions)


def test_every_source_has_extract_and_transform():
    for source in SOURCES:
        assert {f"{source.name}.extract", f"{source.name}.transform"} <= {s.name for s in STEPS}


def test_select_by_stage_and_source():
    assert all(s.stage is Stage.MODELING for s in select(Stage.MODELING))
    assert [s.name for s in select(only=["sbs"])] == ["sbs.extract", "sbs.transform"]
    with pytest.raises(ValueError):
        select(only=["does_not_exist"])


def test_dry_run_writes_nothing_and_reports_pending():
    ctx = PipelineContext(dry_run=True)
    results = run_steps(select(only=["grid", "travel_time"]), ctx)
    assert [r.status for r in results] == [Status.DONE, Status.PENDING]
    assert "dry run" in results[0].detail
