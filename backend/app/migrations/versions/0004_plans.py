"""plans and subscriptions"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

COLUMNS = (
    ("billing_interval", sa.String(length=10)),
    ("trial_ends_at", sa.DateTime()),
    ("subscription_status", sa.String(length=30)),
    ("paid_until", sa.DateTime()),
    ("stripe_customer_id", sa.String(length=100)),
    ("stripe_subscription_id", sa.String(length=100)),
)


def upgrade() -> None:
    # "0", not sa.false(): with an expression SQLite has to rebuild the whole table, which everything else hangs on.
    with op.batch_alter_table("workspaces", schema=None) as batch_op:
        # Everyone who is here already was set up by hand, and keeps everything.
        batch_op.add_column(sa.Column("plan", sa.String(length=20), server_default="managed", nullable=False))
        batch_op.add_column(sa.Column("cancel_at_period_end", sa.Boolean(), server_default="0", nullable=False))
        for name, kind in COLUMNS:
            batch_op.add_column(sa.Column(name, kind, nullable=True))
        batch_op.create_index(batch_op.f("ix_workspaces_stripe_customer_id"), ["stripe_customer_id"], unique=True)


def downgrade() -> None:
    with op.batch_alter_table("workspaces", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_workspaces_stripe_customer_id"))
        for name in ("plan", "cancel_at_period_end", *(n for n, _ in COLUMNS)):
            batch_op.drop_column(name)
