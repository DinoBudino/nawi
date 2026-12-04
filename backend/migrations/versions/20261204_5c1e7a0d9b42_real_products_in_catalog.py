"""Starting catalogue with the Caja's own products (the old placeholders no longer show)."""

import json

import sqlalchemy as sa
from alembic import op

revision = "5c1e7a0d9b42"
down_revision = "39b7d9a201ab"
branch_labels = None
depends_on = None

OLD_PRODUCTS = ("Capital de trabajo", "Ahorro diario", "Crédito grupal", "Microseguro")
OLD_ACTION = "Diferenciarse de las oficinas cercanas (tasa, rapidez, visita)"
NEW_PRODUCTS = (
    ("Microemprendedor Caja Trujillo", "businesses", 150, 90),
    ("+Negocios", "businesses", 250, 80),
    ("Empodérate Mujer", "inclusion", 40, 70),
)


def upgrade():
    bind = op.get_bind()
    bind.execute(
        sa.text("DELETE FROM app.catalog_items WHERE kind = 'product' AND name = ANY(:names)"),
        {"names": list(OLD_PRODUCTS)},
    )
    bind.execute(sa.text("DELETE FROM app.catalog_items WHERE name = :name"), {"name": OLD_ACTION})
    for name, field, value, priority in NEW_PRODUCTS:
        criteria = json.dumps([{"field": field, "op": ">=", "value": value}])
        bind.execute(
            sa.text(
                "INSERT INTO app.catalog_items "
                "(kind, name, description, criteria, priority, active) "
                "SELECT 'product', :name, 'Crédito para negocios.', CAST(:criteria AS jsonb), "
                ":priority, true WHERE NOT EXISTS "
                "(SELECT 1 FROM app.catalog_items WHERE kind = 'product' AND name = :name)"
            ),
            {"name": name, "criteria": criteria, "priority": priority},
        )


def downgrade():
    # The placeholders were never real products; nothing to restore.
    pass
