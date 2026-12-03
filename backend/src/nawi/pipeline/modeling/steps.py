"""Modeling steps: train the demand model on SBS loans, then score Trujillo's cells.

See `nawi.modeling` for the method. `train` records a run in `analytics.model_runs` with its
parameters, data sources and validation metrics; `predict` writes one row per cell to
`analytics.predictions`, SHAP drivers included, which the app reads directly.
"""

import pandas as pd

from nawi.modeling.districts import build_district_table
from nawi.modeling.finance import load_unit_economics
from nawi.modeling.potential import FEATURES, MODEL_PARAMS, province_table, train
from nawi.modeling.scoring import score_cells
from nawi.modeling.store import (
    CELLS_FILE,
    load_inputs,
    load_model,
    save_model,
    write_cells,
    write_predictions,
    write_run,
)
from nawi.pipeline.base import PipelineContext, Stage, Step, StepResult

VERSION = "potential-v2"
PROVINCE = "TRUJILLO"
SOURCES = [
    "SBS créditos por oficina (B-2358, C-1234, C-2234, C-4228)",
    "SBS Caja Trujillo: C-1220, C-1221, C-1231, C-1239, C-1253",
    "INEI Censo 2025 (población por distrito) y PNUD (límites, ingreso, educación)",
    "SUNAT padrón reducido del RUC",
    "Meta densidad de población 2020",
    "Google Open Buildings v3",
    "OpenStreetMap",
    "Caja Trujillo red de agencias",
]


def _context(ctx: PipelineContext) -> dict:
    data = load_inputs(ctx.processed_dir)
    districts = build_district_table(data["districts"], data["offices"], data["taxpayers"])
    provinces = province_table(districts)
    trujillo = provinces[provinces["province"] == PROVINCE].iloc[0]
    offices = data["offices"]
    caja_loans = offices[offices["company"].str.contains("CMAC TRUJILLO")]["loans_k"].sum() * 1000
    econ = load_unit_economics(
        ctx.raw_dir / "sbs", caja_loans, ctx.settings.sbs_year, ctx.settings.sbs_month
    )
    return {"data": data, "provinces": provinces, "trujillo": trujillo, "econ": econ}


class TrainStep(Step):
    name = "train"
    stage = Stage.MODELING
    summary = (
        "Monotone quantile boosting + MAPIE on SBS microfinance loans per province (spatial CV)"
    )
    inputs = ("data/processed/*.parquet", "data/raw/sbs/*.XLS")
    outputs = ("analytics.model_runs", "data/processed/models/potential.pkl")
    depends_on = ("sbs.extract", "census.extract", "sunat.extract")

    def run(self, ctx: PipelineContext) -> StepResult:
        c = _context(ctx)
        model = train(c["provinces"])
        if ctx.dry_run:
            return self.done(len(c["provinces"]), f"dry run: {model.metrics}")
        save_model(model, ctx.processed_dir)
        params = {
            "features": FEATURES,
            "model": "HistGradientBoosting quantile, monotone",
            "model_params": MODEL_PARAMS,
            "unit_economics": c["econ"].as_dict(),
            "trujillo_micro_loans_per_capita": round(
                float(c["trujillo"]["micro_loans_per_capita"])
            ),
            "sbs_period": f"{ctx.settings.sbs_year}-{ctx.settings.sbs_month:02d}",
            "sources": SOURCES,
            # Inputs are real public data; Caja Trujillo's own portfolio is not used.
            "synthetic": False,
        }
        run_id = write_run(ctx.engine, VERSION, params, model.metrics)
        m = model.metrics
        return self.done(
            len(c["provinces"]),
            f"run {run_id}: pinball {m['pinball_reachable']} vs baseline {m['pinball_baseline']}, "
            f"interval coverage {m['interval_coverage_calibration']:.0%}",
        )


class PredictStep(Step):
    name = "predict"
    stage = Stage.MODELING
    summary = "Potential, served, gap, margin, scores and SHAP drivers per cell"
    inputs = ("analytics.model_runs", f"data/processed/{CELLS_FILE}")
    outputs = ("analytics.predictions", "core.cells (name)")
    depends_on = ("train", "build_features")

    def run(self, ctx: PipelineContext) -> StepResult:
        from sqlalchemy import func, select

        from nawi.db.models import ModelRun

        c = _context(ctx)
        model = load_model(ctx.processed_dir)
        cells = pd.read_parquet(ctx.processed_dir / CELLS_FILE)
        osm = c["data"]["osm"]
        scored = score_cells(
            cells,
            model,
            c["econ"],
            float(c["trujillo"]["micro_loans_per_capita"]),
            osm[osm["kind"] == "place"],
        )
        if ctx.dry_run:
            return self.done(len(scored), "dry run: nothing written")
        with ctx.engine.connect() as conn:
            run_id = conn.scalar(select(func.max(ModelRun.id)))
        if run_id is None:
            return self.pending("run `train` first")
        write_cells(ctx.engine, cells, names=scored["name"])
        rows = write_predictions(ctx.engine, run_id, scored)
        profitable = scored[scored["is_profitable"]]
        return self.done(
            rows,
            f"run {run_id}: {len(profitable)} profitable cells, "
            f"gap {int(profitable['gap'].sum()):,} customers in them "
            f"({int(scored['gap'].sum()):,} over all {len(scored)} cells)",
        )


class ExplainStep(Step):
    name = "explain"
    stage = Stage.MODELING
    summary = "SHAP contribution of each feature per cell (written by predict)"
    inputs = ("analytics.predictions",)
    outputs = ("analytics.predictions (shap)",)
    depends_on = ("predict",)

    def run(self, ctx: PipelineContext) -> StepResult:
        return self.done(0, "SHAP drivers are computed and stored by predict")
