"""Command-line interface. Same commands on Linux and Windows: `uv run nawi --help`."""

import logging
import sys

import typer

from nawi.cli import businesses, data, db, pipeline, seed

# Windows consoles default to cp1252, which cannot print the accents and symbols in step
# summaries ("→", "·", "≥"); write UTF-8 everywhere.
for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8", errors="replace")

app = typer.Typer(help="Ñawi · territorial intelligence", no_args_is_help=True)
app.add_typer(db.app, name="db")
app.add_typer(data.app, name="data")
app.add_typer(pipeline.app, name="pipeline")
app.add_typer(seed.app, name="seed")
app.add_typer(businesses.app, name="businesses")


@app.callback()
def main(verbose: bool = typer.Option(False, "--verbose", "-v", help="Debug logging")) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.WARNING,
        format="%(levelname)s %(name)s: %(message)s",
    )


@app.command()
def api(port: int = 8000, reload: bool = False) -> None:
    """Serve the API at http://localhost:8000 (docs at /docs); use --reload if needed."""
    import uvicorn

    uvicorn.run("nawi.api.main:app", host="127.0.0.1", port=port, reload=reload)


@app.command()
def health() -> None:
    """Check the database connection."""
    from nawi.db import is_available

    if is_available():
        typer.secho("Database: OK", fg="green")
    else:
        typer.secho("Database: unavailable (is Docker running?)", fg="red")
        raise typer.Exit(1)


@app.command("eval-assistant")
def eval_assistant(
    only: str | None = typer.Option(None, help="Run a single case by id"),
    repeat: int = typer.Option(1, min=1, help="Run the set N times (GPT is not deterministic)"),
    demo: bool = typer.Option(False, help="Evaluate the rule-based demo instead of GPT"),
    save: bool = typer.Option(True, help="Save a JSON report in data/processed/evals/"),
) -> None:
    """Ask the assistant the 32 evaluation questions and check what it does."""
    import json
    from dataclasses import asdict
    from datetime import datetime

    from nawi.agent.evaluate import TARGET_PASS_RATE, evaluate
    from nawi.config import get_settings
    from nawi.paths import REPO_ROOT
    from nawi.repositories import get_repositories

    settings = get_settings()
    if demo:
        settings = settings.model_copy(update={"openai_api_key": ""})
    elif not settings.openai_api_key:
        typer.secho("OPENAI_API_KEY is empty: add it to .env or use --demo", fg="red")
        raise typer.Exit(1)
    repos = get_repositories()
    mode = "demo" if demo else settings.openai_model
    typer.echo(f"Assistant: {mode} | data: {repos.zones.source} | repeat: {repeat}\n")

    rounds = []
    for i in range(repeat):
        results = evaluate(repos, settings, only=only)
        rounds.append(results)
        for r in results:
            mark = typer.style("PASS", fg="green") if r.passed else typer.style("FAIL", fg="red")
            typer.echo(f"{mark} {r.id:<22} {r.elapsed_ms:>6} ms  tools: {', '.join(r.tools)}")
            for name in r.failed_checks:
                typer.echo(f"       x {name}: {r.details.get(name, '')}")
            for warning in r.warnings:
                typer.secho(f"       ! {warning}", fg="yellow")
        passed = sum(r.passed for r in results)
        rate = passed / len(results)
        colour = "green" if rate >= TARGET_PASS_RATE else "red"
        typer.secho(
            f"\nRound {i + 1}: {passed}/{len(results)} passed ({rate:.0%}) | "
            f"target {TARGET_PASS_RATE:.0%}\n",
            fg=colour,
            bold=True,
        )

    if save:
        folder = REPO_ROOT / "data" / "processed" / "evals"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"assistant_{datetime.now():%Y%m%d_%H%M%S}.json"
        report = {
            "assistant": mode,
            "data_source": repos.zones.source,
            "rounds": [[asdict(r) for r in results] for results in rounds],
        }
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        typer.echo(f"Report: {path}")


@app.command()
def grid(resolution: int = 8) -> None:
    """Count the H3 cells covering Trujillo (computed locally, no database needed)."""
    from nawi.geo.grid import cells

    typer.echo(f"{len(cells(resolution))} H3 cells at resolution {resolution}")
