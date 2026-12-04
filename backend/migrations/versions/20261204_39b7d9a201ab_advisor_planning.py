"""Date-bounded team membership and zone planning; preserve existing records."""

import sqlalchemy as sa
from alembic import op

revision = "39b7d9a201ab"
down_revision = "0547122887c1"
branch_labels = None
depends_on = None


def upgrade():
    for table in ("team_members", "zone_assignments"):
        op.add_column(
            table,
            sa.Column("starts_on", sa.Date(), nullable=False, server_default="1970-01-01"),
            schema="app",
        )
        op.add_column(
            table,
            sa.Column("ends_on", sa.Date(), nullable=False, server_default="9999-12-31"),
            schema="app",
        )
        op.create_check_constraint(f"{table}_dates", table, "starts_on <= ends_on", schema="app")
    primary_key = sa.inspect(op.get_bind()).get_pk_constraint("team_members", schema="app")["name"]
    op.drop_constraint(primary_key, "team_members", schema="app", type_="primary")
    op.create_primary_key(
        "team_members_pkey", "team_members", ["team_id", "user_id", "starts_on"], schema="app"
    )


def downgrade():
    # Multiple periods cannot be collapsed without discarding records.
    op.execute(
        "DO $$ BEGIN IF EXISTS (SELECT 1 FROM app.team_members GROUP BY team_id,user_id "
        "HAVING count(*) > 1) THEN RAISE EXCEPTION 'Multiple membership periods exist'; "
        "END IF; END $$"
    )
    op.drop_constraint("team_members_pkey", "team_members", schema="app", type_="primary")
    op.create_primary_key("team_members_pkey", "team_members", ["team_id", "user_id"], schema="app")
    for table in ("team_members", "zone_assignments"):
        # Created through the naming convention (ck_<table>_<name>): drop it by its real name.
        op.drop_constraint(op.f(f"ck_{table}_{table}_dates"), table, schema="app", type_="check")
        op.drop_column(table, "ends_on", schema="app")
        op.drop_column(table, "starts_on", schema="app")
