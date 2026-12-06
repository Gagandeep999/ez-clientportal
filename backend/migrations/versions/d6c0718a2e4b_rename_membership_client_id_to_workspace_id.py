"""rename membership client_id to workspace_id"""

from alembic import op
import sqlalchemy as sa


revision = "d6c0718a2e4b"
down_revision = "a19d8c6f4e32"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("client_memberships") as batch_op:
        batch_op.alter_column(
            "client_id",
            new_column_name="workspace_id",
            existing_type=sa.Integer(),
            existing_nullable=False,
        )
    op.drop_index("ix_client_memberships_client_id", table_name="client_memberships")
    op.create_index("ix_client_memberships_workspace_id", "client_memberships", ["workspace_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_client_memberships_workspace_id", table_name="client_memberships")
    with op.batch_alter_table("client_memberships") as batch_op:
        batch_op.alter_column(
            "workspace_id",
            new_column_name="client_id",
            existing_type=sa.Integer(),
            existing_nullable=False,
        )
    op.create_index("ix_client_memberships_client_id", "client_memberships", ["client_id"], unique=False)
