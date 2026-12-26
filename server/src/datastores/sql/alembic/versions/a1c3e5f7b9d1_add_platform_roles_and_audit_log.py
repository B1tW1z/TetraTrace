"""Add TetraTrace platform roles and the audit log

Revision ID: a1c3e5f7b9d1
Revises: 49974ebaed96
Create Date: 2026-12-26 20:00:00

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a1c3e5f7b9d1"
down_revision: Union[str, None] = "49974ebaed96"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "user",
        sa.Column("role", sa.Unicode(length=32), nullable=False, server_default="analyst"),
    )
    op.create_index(op.f("ix_user_role"), "user", ["role"], unique=False)
    # Existing admins keep full rights under the new role model.
    op.execute("UPDATE \"user\" SET role = 'admin' WHERE is_admin")

    op.create_table(
        "auditlog",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=True),
        sa.Column("username", sa.UnicodeText(), nullable=True),
        sa.Column("action", sa.Unicode(length=64), nullable=False),
        sa.Column("method", sa.Unicode(length=16), nullable=False),
        sa.Column("path", sa.UnicodeText(), nullable=False),
        sa.Column("status_code", sa.Integer(), nullable=False),
        sa.Column("ip_address", sa.Unicode(length=64), nullable=True),
        sa.Column("detail", sa.UnicodeText(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("purged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_purged", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.ForeignKeyConstraint(["user_id"], ["user.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_auditlog_user_id"), "auditlog", ["user_id"], unique=False)
    op.create_index(op.f("ix_auditlog_username"), "auditlog", ["username"], unique=False)
    op.create_index(op.f("ix_auditlog_action"), "auditlog", ["action"], unique=False)
    op.create_index(op.f("ix_auditlog_status_code"), "auditlog", ["status_code"], unique=False)
    op.create_index(op.f("ix_auditlog_created_at"), "auditlog", ["created_at"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_auditlog_created_at"), table_name="auditlog")
    op.drop_index(op.f("ix_auditlog_status_code"), table_name="auditlog")
    op.drop_index(op.f("ix_auditlog_action"), table_name="auditlog")
    op.drop_index(op.f("ix_auditlog_username"), table_name="auditlog")
    op.drop_index(op.f("ix_auditlog_user_id"), table_name="auditlog")
    op.drop_table("auditlog")
    op.drop_index(op.f("ix_user_role"), table_name="user")
    op.drop_column("user", "role")
