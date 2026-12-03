"""Synthetic portfolio calibrated to public SBS figures."""

from nawi.pipeline.base import PipelineContext, Source, StepResult


class SyntheticPortfolioSource(Source):
    name = "synthetic_portfolio"
    title = "Synthetic portfolio calibrated to public SBS figures"
    license = "generated in-house"
    raw_inputs = ("raw.sbs_district_credit",)
    raw_tables = ("raw.synthetic_customers",)
    core_tables = ("core.portfolio_cells",)

    def extract(self, ctx: PipelineContext) -> StepResult:
        return self.pending("extract", "generate synthetic customers matching SBS district totals")

    def transform(self, ctx: PipelineContext) -> StepResult:
        return self.pending(
            "transform", "aggregate per H3 cell and drop cells below the k-anonymity threshold"
        )
