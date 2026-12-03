"""Data pipeline: raw → core → features → modeling.

Each unit of work is a `Step`. Steps are registered in `nawi.pipeline.registry` and run
with `uv run nawi pipeline run <stage>`.
"""
