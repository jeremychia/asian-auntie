"""add_item_save_token

Revision ID: cd7f8d696fa5
Revises: c0d1e2f3a4b5
Create Date: 2026-12-30 00:00:00.000000

"""

from alembic import op
import sqlalchemy as sa

revision = "cd7f8d696fa5"
down_revision = "c0d1e2f3a4b5"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("items", schema=None) as batch_op:
        batch_op.add_column(sa.Column("save_token", sa.String(32), nullable=True))
        batch_op.create_unique_constraint("uq_items_save_token", ["save_token"])


def downgrade():
    with op.batch_alter_table("items", schema=None) as batch_op:
        batch_op.drop_constraint("uq_items_save_token", type_="unique")
        batch_op.drop_column("save_token")
