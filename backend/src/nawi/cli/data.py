"""`nawi data …`: check that this computer builds from the same raw data as the team."""

import typer

app = typer.Typer(help="Raw data fingerprints (same data → same figures)", no_args_is_help=True)

LABELS = {
    "different": ("DISTINTO", "red"),
    "missing": ("FALTA", "yellow"),
    "extra": ("NO REGISTRADO", "yellow"),
}


@app.command()
def check() -> None:
    """Compare data/raw with the fingerprints in data_manifest.json."""
    from nawi.paths import RAW_DATA_DIR
    from nawi.pipeline import manifest

    result = manifest.compare(RAW_DATA_DIR, manifest.load())
    for kind, (label, color) in LABELS.items():
        for name in result[kind]:
            typer.secho(f"{label:<14} data/raw/{name}", fg=color)
    ok, total = len(result["ok"]), len(manifest.load())
    if result["different"] or result["missing"]:
        typer.secho(
            f"{ok} de {total} archivos coinciden: las cifras pueden salir distintas. Copia los "
            "archivos que faltan o difieren desde la computadora de referencia.",
            fg="red",
        )
        raise typer.Exit(1)
    typer.secho(f"Los {total} archivos coinciden: el pipeline dará las mismas cifras.", fg="green")


@app.command()
def snapshot() -> None:
    """Record the current data/raw as the reference (after a deliberate data update)."""
    from nawi.paths import RAW_DATA_DIR
    from nawi.pipeline import manifest

    current = manifest.snapshot(RAW_DATA_DIR)
    manifest.save(current)
    typer.echo(f"{len(current)} archivos registrados en {manifest.MANIFEST.name}")
