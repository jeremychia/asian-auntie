"""backfill_item_standard_names

Revision ID: b9c0d1e2f3a4
Revises: a8b9c0d1e2f3
Create Date: 2026-12-30 00:00:00.000000

"""

from alembic import op
import sqlalchemy as sa

from pantry_core.matching import normalize_ingredient

revision = "b9c0d1e2f3a4"
down_revision = "a8b9c0d1e2f3"
branch_labels = None
depends_on = None

items = sa.table(
    "items",
    sa.column("id", sa.Integer),
    sa.column("name", sa.String),
    sa.column("standard_name", sa.String),
)


def upgrade():
    connection = op.get_bind()
    missing = connection.execute(
        sa.select(items.c.id, items.c.name).where(items.c.standard_name.is_(None))
    ).all()
    for item_id, name in missing:
        standard_name = normalize_ingredient(name)
        if standard_name:
            connection.execute(
                items.update()
                .where(items.c.id == item_id)
                .values(standard_name=standard_name)
            )


def downgrade():
    pass  # the filled-in names are indistinguishable from ones set when the item was added
