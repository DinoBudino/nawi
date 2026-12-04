"""A product's criterion may carry its capture action (one per product).

Existing actions whose criteria are the same as a product's (as the starting catalogue had)
become that product's action: the highest-priority one per product, each action once.
"""

import json

import sqlalchemy as sa
from alembic import op

revision = "a41c9e2d7b35"
down_revision = "8d2f4b6c1e90"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("catalog_items", sa.Column("action", sa.Text()), schema="app")
    bind = op.get_bind()
    products = bind.execute(
        sa.text(
            "SELECT id, criteria FROM app.catalog_items WHERE kind = 'product' "
            "ORDER BY priority DESC, id"
        )
    ).all()
    for product_id, criteria in products:
        match = bind.execute(
            sa.text(
                "SELECT id, name FROM app.catalog_items WHERE kind = 'action' "
                "AND criteria = CAST(:criteria AS jsonb) ORDER BY priority DESC, id LIMIT 1"
            ),
            {"criteria": json.dumps(criteria or [])},
        ).first()
        if match is None:
            continue
        bind.execute(
            sa.text("UPDATE app.catalog_items SET action = :name WHERE id = :id"),
            {"name": match.name, "id": product_id},
        )
        bind.execute(sa.text("DELETE FROM app.catalog_items WHERE id = :id"), {"id": match.id})


def downgrade():
    # Turn each product's action back into an action of its own, with the same criteria.
    op.execute(
        "INSERT INTO app.catalog_items (kind, name, description, criteria, priority, active) "
        "SELECT 'action', action, '', criteria, greatest(priority - 10, 1), active "
        "FROM app.catalog_items WHERE kind = 'product' AND action IS NOT NULL"
    )
    op.drop_column("catalog_items", "action", schema="app")
