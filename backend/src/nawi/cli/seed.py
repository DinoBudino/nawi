"""Synthetic pilot data: demo users, then the portfolio, RCC and activity history."""

from datetime import date

import typer

app = typer.Typer(
    help="Create the synthetic pilot data (users, portfolio, RCC)", no_args_is_help=True
)


@app.command()
def users(seed: int = typer.Option(42, help="Random seed for names")) -> None:
    """Create the demo users of Sede 2 (password: DEMO_PASSWORD in .env)."""
    from nawi.config import get_settings
    from nawi.db import get_engine
    from nawi.synthetic.store import seed_users

    password = get_settings().demo_password
    if not password:
        typer.secho("Set DEMO_PASSWORD in .env first (at least 8 characters)", fg="red")
        raise typer.Exit(1)
    count = seed_users(get_engine(), password, seed)
    typer.secho(f"{count} demo users created (jefe.zonal, lider.*, asesor.*)", fg="green")


@app.command()
def portfolio(
    seed: int = typer.Option(42, help="Random seed"),
    as_of: str = typer.Option("", help="Reference date YYYY-MM-DD (default: today)"),
) -> None:
    """Synthetic portfolio of the Sede Institucional, RCC, assignments and 2 weeks of activity."""
    from nawi.db import get_engine
    from nawi.synthetic.store import seed_portfolio

    day = date.fromisoformat(as_of) if as_of else date.today()
    data = seed_portfolio(get_engine(), day, seed)
    prospects = len(data.debtors) - len(data.clients)
    typer.secho(
        f"Portfolio: {len(data.clients)} loans | RCC: {len(data.debtors)} people "
        f"({prospects} prospects), {len(data.debts)} debts | {len(data.assignments)} zone "
        f"assignments | {len(data.activities)} past activities (all synthetic)",
        fg="green",
    )
