"""add email otp verification

Revision ID: 9c4e2f1a7b3d
Revises: 6fffbbcc7280
Create Date: 2026-12-22 15:50:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "9c4e2f1a7b3d"
down_revision: Union[str, Sequence[str], None] = "6fffbbcc7280"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add users.is_verified (defaulting existing users to TRUE) and email_otps table."""
    op.add_column(
        "users",
        sa.Column(
            "is_verified",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
    )

    op.create_table(
        "email_otps",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("otp_hash", sa.String(length=128), nullable=False),
        sa.Column("verification_token_hash", sa.String(length=128), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "attempts",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "is_used",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "ix_email_otps_user_created",
        "email_otps",
        ["user_id", "created_at"],
    )


def downgrade() -> None:
    """Safely remove email_otps table and users.is_verified column."""
    op.drop_index("ix_email_otps_user_created", table_name="email_otps")
    op.drop_table("email_otps")
    op.drop_column("users", "is_verified")
