"""add workspace-scoped administrator roles

Revision ID: 48ce4b9017ad
Revises: d6c0718a2e4b
Create Date: 2026-12-06
"""

from alembic import op
import sqlalchemy as sa


revision = "48ce4b9017ad"
down_revision = "d6c0718a2e4b"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "client_memberships",
        sa.Column("role", sa.String(length=16), server_default="client", nullable=False),
    )
    op.add_column(
        "client_invitations",
        sa.Column("role", sa.String(length=16), server_default="client", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("client_invitations", "role")
    op.drop_column("client_memberships", "role")
