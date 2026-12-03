"""Run pipeline steps in order and collect their results."""

import logging
from collections.abc import Iterable

from nawi.pipeline.base import PipelineContext, Status, Step, StepResult

log = logging.getLogger(__name__)


def run_steps(steps: Iterable[Step], ctx: PipelineContext) -> list[StepResult]:
    """Run each step; a failing step is reported and stops the run."""
    results = []
    for step in steps:
        log.info("Running %s", step.name)
        try:
            result = step.run(ctx)
        except Exception as exc:  # report any failure as a result, then stop
            log.exception("Step %s failed", step.name)
            results.append(StepResult(step.name, Status.FAILED, detail=str(exc)))
            break
        results.append(result)
    return results
