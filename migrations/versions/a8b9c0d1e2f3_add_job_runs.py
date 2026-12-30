"""add_job_runs

Revision ID: a8b9c0d1e2f3
Revises: 9aa208aa4692
Create Date: 2026-12-30 00:00:00.000000

"""

from alembic import op
import sqlalchemy as sa

revision = "a8b9c0d1e2f3"
down_revision = "9aa208aa4692"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "job_runs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("job_name", sa.String(length=64), nullable=False),
        sa.Column("run_date", sa.Date(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("job_name", "run_date", name="uq_job_run"),
    )


def downgrade():
    op.drop_table("job_runs")
