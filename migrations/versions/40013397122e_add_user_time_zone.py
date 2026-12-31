"""add_user_time_zone

Revision ID: 40013397122e
Revises: cd7f8d696fa5
Create Date: 2026-12-31 00:00:00.000000

"""

from alembic import op
import sqlalchemy as sa

revision = "40013397122e"
down_revision = "cd7f8d696fa5"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.add_column(sa.Column("time_zone", sa.String(64), nullable=True))


def downgrade():
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.drop_column("time_zone")
