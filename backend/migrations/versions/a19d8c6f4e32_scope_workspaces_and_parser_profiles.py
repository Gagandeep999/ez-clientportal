"""scope parser profiles to workspaces and assign workspace codes

Revision ID: a19d8c6f4e32
Revises: 42b647af0d2a
Create Date: 2026-12-06
"""

import secrets
import string

from alembic import op
import sqlalchemy as sa


revision = "a19d8c6f4e32"
down_revision = "42b647af0d2a"
branch_labels = None
depends_on = None


def _new_code(used_codes: set[str]) -> str:
    alphabet = string.ascii_uppercase + string.digits
    while True:
        code = "".join(secrets.choice(alphabet) for _ in range(3))
        if code not in used_codes:
            used_codes.add(code)
            return code


def upgrade() -> None:
    op.add_column("client_workspaces", sa.Column("workspace_code", sa.String(length=3), nullable=True))
    op.add_column("parser_profiles", sa.Column("client_id", sa.Integer(), nullable=True))

    bind = op.get_bind()
    workspace_table = sa.table(
        "client_workspaces",
        sa.column("id", sa.Integer()),
        sa.column("workspace_code", sa.String(length=3)),
    )
    profile_table = sa.table(
        "parser_profiles",
        sa.column("id", sa.Integer()),
        sa.column("client_id", sa.Integer()),
        sa.column("name", sa.String(length=120)),
        sa.column("configuration", sa.JSON()),
        sa.column("is_active", sa.Boolean()),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    batch_table = sa.table(
        "import_batches",
        sa.column("client_id", sa.Integer()),
        sa.column("parser_profile_id", sa.Integer()),
    )
    draft_table = sa.table(
        "import_drafts",
        sa.column("client_id", sa.Integer()),
        sa.column("parser_profile_id", sa.Integer()),
    )

    workspaces = bind.execute(sa.select(workspace_table.c.id).order_by(workspace_table.c.id)).all()
    used_codes: set[str] = set()
    for (workspace_id,) in workspaces:
        bind.execute(
            workspace_table.update()
            .where(workspace_table.c.id == workspace_id)
            .values(workspace_code=_new_code(used_codes))
        )

    legacy_name_constraint = next(
        (
            constraint
            for constraint in sa.inspect(bind).get_unique_constraints("parser_profiles")
            if constraint.get("column_names") == ["name"]
        ),
        None,
    )
    with op.batch_alter_table(
        "parser_profiles",
        naming_convention={"uq": "uq_%(table_name)s_%(column_0_name)s"},
    ) as batch_op:
        if legacy_name_constraint is not None:
            batch_op.drop_constraint(
                legacy_name_constraint.get("name") or "uq_parser_profiles_name",
                type_="unique",
            )

    old_profiles = bind.execute(
        sa.select(
            profile_table.c.id,
            profile_table.c.name,
            profile_table.c.configuration,
            profile_table.c.is_active,
            profile_table.c.created_at,
            profile_table.c.updated_at,
        ).order_by(profile_table.c.id)
    ).all()
    for profile in old_profiles:
        if not workspaces:
            bind.execute(profile_table.delete().where(profile_table.c.id == profile.id))
            continue

        first_workspace_id = workspaces[0].id
        bind.execute(
            profile_table.update()
            .where(profile_table.c.id == profile.id)
            .values(client_id=first_workspace_id)
        )
        for (workspace_id,) in workspaces[1:]:
            result = bind.execute(
                profile_table.insert().values(
                    client_id=workspace_id,
                    name=profile.name,
                    configuration=profile.configuration,
                    is_active=profile.is_active,
                    created_at=profile.created_at,
                    updated_at=profile.updated_at,
                )
            )
            copied_profile_id = result.inserted_primary_key[0]
            bind.execute(
                batch_table.update()
                .where(
                    batch_table.c.client_id == workspace_id,
                    batch_table.c.parser_profile_id == profile.id,
                )
                .values(parser_profile_id=copied_profile_id)
            )
            bind.execute(
                draft_table.update()
                .where(
                    draft_table.c.client_id == workspace_id,
                    draft_table.c.parser_profile_id == profile.id,
                )
                .values(parser_profile_id=copied_profile_id)
            )

    with op.batch_alter_table("client_workspaces") as batch_op:
        batch_op.alter_column(
            "workspace_code",
            existing_type=sa.String(length=3),
            nullable=False,
        )
    op.create_index(
        "uq_client_workspaces_workspace_code",
        "client_workspaces",
        ["workspace_code"],
        unique=True,
    )

    with op.batch_alter_table(
        "parser_profiles",
        naming_convention={"uq": "uq_%(table_name)s_%(column_0_name)s"},
    ) as batch_op:
        batch_op.alter_column("client_id", existing_type=sa.Integer(), nullable=False)
        batch_op.create_foreign_key(
            "fk_parser_profiles_client_id_client_workspaces",
            "client_workspaces",
            ["client_id"],
            ["id"],
            ondelete="CASCADE",
        )
        batch_op.create_index("ix_parser_profiles_client_id", ["client_id"], unique=False)
        batch_op.create_unique_constraint(
            "uq_parser_profile_client_name",
            ["client_id", "name"],
        )


def downgrade() -> None:
    bind = op.get_bind()
    workspace_table = sa.table(
        "client_workspaces",
        sa.column("id", sa.Integer()),
        sa.column("workspace_code", sa.String(length=3)),
    )
    profile_table = sa.table(
        "parser_profiles",
        sa.column("id", sa.Integer()),
        sa.column("client_id", sa.Integer()),
        sa.column("name", sa.String(length=120)),
    )
    workspaces = {
        workspace_id: workspace_code
        for workspace_id, workspace_code in bind.execute(
            sa.select(workspace_table.c.id, workspace_table.c.workspace_code)
        ).all()
    }

    seen_names: set[str] = set()
    profiles = bind.execute(
        sa.select(profile_table.c.id, profile_table.c.client_id, profile_table.c.name)
        .order_by(profile_table.c.id)
    ).all()
    for profile in profiles:
        if profile.name in seen_names:
            code = workspaces.get(profile.client_id, "WS")
            bind.execute(
                profile_table.update()
                .where(profile_table.c.id == profile.id)
                .values(name=f"{profile.name} [{code}]")
            )
        seen_names.add(profile.name)

    op.drop_index("uq_client_workspaces_workspace_code", table_name="client_workspaces")
    op.drop_column("client_workspaces", "workspace_code")
    with op.batch_alter_table(
        "parser_profiles",
        naming_convention={"uq": "uq_%(table_name)s_%(column_0_name)s"},
    ) as batch_op:
        batch_op.drop_constraint("uq_parser_profile_client_name", type_="unique")
        batch_op.drop_index("ix_parser_profiles_client_id")
        batch_op.drop_constraint("fk_parser_profiles_client_id_client_workspaces", type_="foreignkey")
        batch_op.drop_column("client_id")
        batch_op.create_unique_constraint("uq_parser_profiles_name", ["name"])
