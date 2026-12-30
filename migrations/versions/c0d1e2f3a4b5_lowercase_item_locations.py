"""lowercase_item_locations

Revision ID: c0d1e2f3a4b5
Revises: b9c0d1e2f3a4
Create Date: 2026-12-30 00:00:00.000000

"""

from alembic import op
import sqlalchemy as sa

revision = "c0d1e2f3a4b5"
down_revision = "b9c0d1e2f3a4"
branch_labels = None
depends_on = None

items = sa.table("items", sa.column("location", sa.String))


def upgrade():
    # the manual add form saved the label as shown, so "Fridge" and "fridge" were two zones
    op.execute(
        items.update()
        .where(items.c.location != sa.func.lower(items.c.location))
        .values(location=sa.func.lower(items.c.location))
    )


def downgrade():
    pass
