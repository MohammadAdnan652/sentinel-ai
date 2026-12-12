"""accounts that wait for approval"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Changed in place. Rebuilding this table would delete the rows that refer to it.
    op.add_column(
        "users", sa.Column("pending", sa.Boolean(), server_default=sa.text("0"), nullable=False)
    )


def downgrade() -> None:
    # Without this column a request would look like a deactivated account, so none are kept.
    op.execute("DELETE FROM users WHERE pending = 1")
    op.drop_column("users", "pending")
