"""`nawi db …`: database migrations (Alembic) without remembering Alembic's flags."""

import typer

app = typer.Typer(help="Database migrations", no_args_is_help=True)


def _config():
    from alembic.config import Config

    from nawi.paths import ALEMBIC_INI

    return Config(str(ALEMBIC_INI))


@app.command()
def upgrade(revision: str = "head") -> None:
    """Apply migrations (default: all)."""
    from alembic import command

    command.upgrade(_config(), revision)


@app.command()
def downgrade(revision: str = typer.Argument(..., help="Target revision, e.g. -1 or base")) -> None:
    """Revert migrations."""
    from alembic import command

    command.downgrade(_config(), revision)


@app.command()
def revision(message: str = typer.Option(..., "--message", "-m")) -> None:
    """Create a migration from the changes in nawi/db/models.py. Review it before committing."""
    from alembic import command

    command.revision(_config(), message=message, autogenerate=True)


@app.command()
def current() -> None:
    """Show the revision the database is at."""
    from alembic import command

    command.current(_config(), verbose=False)


@app.command()
def check() -> None:
    """Fail if models.py has changes that are not in a migration."""
    from alembic import command

    command.check(_config())
