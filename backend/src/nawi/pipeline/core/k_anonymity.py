"""Guarantee that no stored aggregate describes fewer than k customers."""

from nawi.pipeline.base import PipelineContext, Stage, Step, StepResult


class KAnonymityStep(Step):
    name = "k_anonymity"
    stage = Stage.CORE
    summary = "Audit core.portfolio_cells against the k-anonymity threshold"
    inputs = ("core.portfolio_cells",)
    depends_on = ("synthetic_portfolio.transform",)

    def run(self, ctx: PipelineContext) -> StepResult:
        return self.pending(
            f"fail the run if any cell has fewer than k={ctx.settings.k_anonymity} customers"
        )
