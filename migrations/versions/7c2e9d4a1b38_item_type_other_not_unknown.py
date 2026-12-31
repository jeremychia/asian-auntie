"""item_type_other_not_unknown

Revision ID: 7c2e9d4a1b38
Revises: 40013397122e
Create Date: 2026-12-31 00:00:00.000000

"""

from alembic import op

revision = "7c2e9d4a1b38"
down_revision = "40013397122e"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("update items set item_type = 'other' where item_type = 'unknown'")


def downgrade():
    # the items that were unknown can no longer be told apart from other
    pass
