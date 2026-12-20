"""Store owner-scoped execution records for the developer control plane."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "20261218_0003"
down_revision = "20261216_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "control_runs",
        sa.Column("task_id", sa.Uuid(), sa.ForeignKey("tasks.id"), primary_key=True),
        sa.Column("owner", sa.String(64), nullable=False),
        sa.Column("recipe", sa.String(32), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("events", JSONB(), nullable=False),
        sa.Column("checks", JSONB(), nullable=False),
        sa.Column("patch", sa.Text(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_control_runs_owner", "control_runs", ["owner"])


def downgrade() -> None:
    # Dropping ownership metadata could expose private titles via the legacy API.
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT FROM control_runs)")):
        raise RuntimeError("Archive private tasks and runs before downgrading")
    op.drop_table("control_runs")
