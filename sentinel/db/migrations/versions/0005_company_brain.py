"""connections between people, decisions and projects, read from the documents"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "documents",
        sa.Column("mapped_by", sa.String(160), server_default=sa.text("''"), nullable=False),
    )
    op.create_table(
        "facts",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("project_id", sa.String(32), sa.ForeignKey("projects.id"), nullable=False),
        sa.Column(
            "document_id",
            sa.String(32),
            sa.ForeignKey("documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "chunk_id",
            sa.String(32),
            sa.ForeignKey("chunks.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("subject", sa.String(120), nullable=False),
        sa.Column("subject_kind", sa.String(20), nullable=False),
        sa.Column("relation", sa.String(60), nullable=False),
        sa.Column("object", sa.String(120), nullable=False),
        sa.Column("object_kind", sa.String(20), nullable=False),
        sa.Column("quote", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    for column in ("project_id", "document_id", "chunk_id"):
        op.create_index(f"ix_facts_{column}", "facts", [column])


def downgrade() -> None:
    op.drop_table("facts")
    op.drop_column("documents", "mapped_by")
