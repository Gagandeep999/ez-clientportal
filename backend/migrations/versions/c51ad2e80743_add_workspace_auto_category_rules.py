"""add workspace-scoped auto-categorization rules

Revision ID: c51ad2e80743
Revises: a19d8c6f4e32
Create Date: 2026-12-10
"""

from alembic import op
import sqlalchemy as sa


revision = "c51ad2e80743"
down_revision = "48ce4b9017ad"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "auto_category_rules",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("client_id", sa.Integer(), nullable=False),
        sa.Column("pattern", sa.String(length=255), nullable=False),
        sa.Column("category_id", sa.Integer(), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["category_id"], ["categories.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["client_id"], ["client_workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("client_id", "priority", name="uq_auto_category_rule_client_priority"),
    )
    op.create_index("ix_auto_category_rules_client_id", "auto_category_rules", ["client_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_auto_category_rules_client_id", table_name="auto_category_rules")
    op.drop_table("auto_category_rules")
