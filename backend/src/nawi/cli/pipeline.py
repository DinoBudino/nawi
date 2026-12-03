"""`nawi pipeline …`: list and run pipeline steps."""

from typing import Annotated

import typer

from nawi.pipeline.base import PipelineContext, Stage, Status

app = typer.Typer(help="Data pipeline: raw → core → features → modeling", no_args_is_help=True)

_COLORS = {Status.DONE: "green", Status.PENDING: "yellow", Status.FAILED: "red"}


@app.command("list")
def list_steps() -> None:
    """Show every step in execution order."""
    from nawi.pipeline.registry import STEPS

    for stage in Stage:
        typer.secho(f"\n{stage.value}", bold=True)
        for step in (s for s in STEPS if s.stage is stage):
            typer.echo(f"  {step.name:<30} {step.summary}")
            if step.outputs:
                typer.echo(f"  {'':<30} -> {', '.join(step.outputs)}")


@app.command()
def run(
    stage: Annotated[Stage | None, typer.Argument(help="Stage to run; omit to run all")] = None,
    only: Annotated[list[str] | None, typer.Option(help="Step or source name")] = None,
    dry_run: Annotated[bool, typer.Option(help="Compute without writing")] = False,
) -> None:
    """Run the steps of a stage (or the whole pipeline)."""
    from nawi.pipeline.registry import select
    from nawi.pipeline.runner import run_steps

    try:
        steps = select(stage, only or ())
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from exc

    results = run_steps(steps, PipelineContext(dry_run=dry_run))
    for r in results:
        rows = f" ({r.rows} rows)" if r.status is Status.DONE else ""
        typer.secho(f"{r.status.value:<8} {r.step}{rows}", fg=_COLORS[r.status], nl=False)
        typer.echo(f"  {r.detail}" if r.detail else "")
    _warn_if_data_differs()
    if any(r.status is Status.FAILED for r in results):
        raise typer.Exit(1)


def _warn_if_data_differs() -> None:
    """Same code + same raw data = same figures; say so when the data is not the team's."""
    from nawi.paths import RAW_DATA_DIR
    from nawi.pipeline import manifest

    result = manifest.compare(RAW_DATA_DIR, manifest.load())
    changed = result["different"] + result["missing"]
    if changed:
        typer.secho(
            f"\nAviso: {len(changed)} archivo(s) de data/raw no coinciden con los del equipo "
            f"({', '.join(changed[:3])}{'…' if len(changed) > 3 else ''}): las cifras pueden "
            "salir distintas. Detalle: uv run nawi data check",
            fg="yellow",
        )
