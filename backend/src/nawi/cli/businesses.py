"""Place SUNAT businesses on the map: OSM always (free), Google only if asked and confirmed."""

import json

import typer

app = typer.Typer(help="SUNAT businesses with an address, placed on the map", no_args_is_help=True)


@app.command()
def locate(
    google_max: int = typer.Option(
        0, "--google-max", help="Google requests allowed for addresses OSM could not place (≤ 5000)"
    ),
    confirm: bool = typer.Option(
        False, "--confirm", help="Really call Google; without it, Google is only a dry run"
    ),
) -> None:
    """Place every active business of Trujillo with OSM and load core.business_registry.

    Google Geocoding is a fallback for what OSM leaves out. It needs both
    --google-max N and --confirm; otherwise the command only reports how many requests it
    would make. A monthly counter (data/processed/geocode_usage.json) never lets the total
    pass 5,000, and answers are cached so an address is never asked twice.
    """
    import pandas as pd
    from shapely.geometry import Point, shape

    from nawi.config import get_settings
    from nawi.db import get_engine
    from nawi.geocode.google import MONTHLY_CAP, BudgetError, geocode
    from nawi.geocode.store import load_registry
    from nawi.paths import PROCESSED_DATA_DIR, RAW_DATA_DIR
    from nawi.pipeline.sources.sunat import ZIP_NAME
    from nawi.pipeline.sources.sunat_businesses import (
        DISTRICTS_FILE,
        OUTPUT,
        PROVINCE,
        REPORT,
        coverage,
        locate_registry,
        read_registry,
    )

    if not 0 <= google_max <= MONTHLY_CAP:
        typer.secho(f"--google-max must be between 0 and {MONTHLY_CAP}", fg="red")
        raise typer.Exit(1)

    typer.echo("Reading the SUNAT padrón and matching addresses with OSM (free, local)…")
    df = locate_registry(read_registry(RAW_DATA_DIR / "sunat" / ZIP_NAME), RAW_DATA_DIR)
    report = coverage(df)
    typer.echo(f"OSM: {report['by_level']}")

    missing = df["geocode_level"] == "sin_ubicar"
    queries = {
        i: f"{df.at[i, 'address']}, {df.at[i, 'district']}, Trujillo, La Libertad, Perú"
        for i in df.index[missing]
        if df.at[i, "address"]
    }
    try:
        run = geocode(
            queries.values(),
            max_requests=google_max,
            dry_run=not confirm,
            api_key=get_settings().google_geocoding_api_key or None,
            usage_path=PROCESSED_DATA_DIR / "geocode_usage.json",
            cache_path=PROCESSED_DATA_DIR / "geocode_cache.parquet",
        )
    except BudgetError as exc:
        typer.secho(str(exc), fg="red")
        raise typer.Exit(1) from None

    districts = json.loads((RAW_DATA_DIR / DISTRICTS_FILE).read_text(encoding="utf-8"))
    polygons = {
        str(f["properties"]["ubigeo"]): shape(f["geometry"]).buffer(0.003)
        for f in districts["features"]
        if str(f["properties"].get("ubigeo", "")).startswith(PROVINCE)
    }
    placed = 0
    for i, query in queries.items():
        point = run.results.get(query)
        polygon = polygons.get(df.at[i, "ubigeo"])
        if point and polygon is not None and polygon.contains(Point(point[1], point[0])):
            df.loc[i, ["geocode_level", "lat", "lng"]] = ["google_calle", point[0], point[1]]
            placed += 1

    typer.echo(
        f"Google: {len(queries)} addresses left by OSM · {run.from_cache} from cache · "
        f"{run.requested} requested now · {run.used_this_month}/{MONTHLY_CAP} used this month"
    )
    if not confirm and google_max:
        typer.secho(
            f"Dry run: {run.would_request} requests would go to Google. "
            "Nothing was sent; add --confirm to send them.",
            fg="yellow",
        )
    elif not google_max and len(queries) - run.from_cache:
        typer.echo("Google is off (no --google-max): those addresses stay «sin ubicar».")

    PROCESSED_DATA_DIR.mkdir(parents=True, exist_ok=True)
    df.to_parquet(PROCESSED_DATA_DIR / OUTPUT, index=False)
    final = coverage(df)
    final["google_placed"] = placed
    (PROCESSED_DATA_DIR / REPORT).write_text(json.dumps(final, indent=2), encoding="utf-8")
    rows = load_registry(get_engine(), pd.read_parquet(PROCESSED_DATA_DIR / OUTPUT))
    typer.secho(
        f"{rows:,} businesses in core.business_registry · located {final['located_share']:.1%} "
        f"· {final['by_level']}",
        fg="green",
    )
