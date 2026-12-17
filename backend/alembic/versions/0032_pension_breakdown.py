"""Previdenza: ripartizione del contributo e spese (import estratto conto)

Revision ID: 0032
Revises: 0031
Create Date: 2026-12-17
"""
import sqlalchemy as sa
from alembic import op

revision = "0032"
down_revision = "0031"
branch_labels = None
depends_on = None

_COLUMNS = ("employee", "employer", "tfr", "other", "fees")


def upgrade() -> None:
    for name in _COLUMNS:
        op.add_column("pension_entries", sa.Column(name, sa.Float(), nullable=False, server_default="0"))


def downgrade() -> None:
    for name in reversed(_COLUMNS):
        op.drop_column("pension_entries", name)
