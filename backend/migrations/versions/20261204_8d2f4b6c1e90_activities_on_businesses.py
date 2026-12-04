"""An activity is about a person (DNI) or a business of an assigned zone (RUC)."""

import sqlalchemy as sa
from alembic import op

revision = "8d2f4b6c1e90"
down_revision = "5c1e7a0d9b42"
branch_labels = None
depends_on = None


def upgrade():
    op.alter_column("client_activities", "dni", nullable=True, schema="app")
    op.add_column("client_activities", sa.Column("ruc", sa.String(11)), schema="app")
    op.create_index(
        op.f("ix_app_client_activities_ruc"), "client_activities", ["ruc"], schema="app"
    )
    op.create_check_constraint(
        "person_or_business",
        "client_activities",
        "(dni IS NOT NULL) <> (ruc IS NOT NULL)",
        schema="app",
    )


def downgrade():
    op.execute("DELETE FROM app.client_activities WHERE dni IS NULL")
    op.drop_constraint(
        op.f("ck_client_activities_person_or_business"),
        "client_activities",
        schema="app",
        type_="check",
    )
    op.drop_index(op.f("ix_app_client_activities_ruc"), "client_activities", schema="app")
    op.drop_column("client_activities", "ruc", schema="app")
    op.alter_column("client_activities", "dni", nullable=False, schema="app")
