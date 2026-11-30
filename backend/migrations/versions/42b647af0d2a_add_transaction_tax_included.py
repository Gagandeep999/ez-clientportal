"""add transaction tax included flag

Revision ID: 42b647af0d2a
Revises: e79fb98e74d5
Create Date: 2026-11-30
"""

from alembic import op
import sqlalchemy as sa


revision = "42b647af0d2a"
down_revision = "e79fb98e74d5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "transactions",
        sa.Column("tax_included", sa.Boolean(), server_default=sa.false(), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("transactions", "tax_included")
