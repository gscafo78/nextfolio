"""Previdenza: la mora non è un versamento (conta nel rendimento, come per Cometa)

Revision ID: 0033
Revises: 0032
Create Date: 2026-12-17
"""
from alembic import op

revision = "0033"
down_revision = "0032"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "UPDATE pension_entries SET kind = 'MORA', other = 0 "
        "WHERE kind = 'CONTRIBUTION' AND notes LIKE 'Import Cometa: Mora %'"
    )


def downgrade() -> None:
    op.execute("UPDATE pension_entries SET kind = 'CONTRIBUTION', other = amount WHERE kind = 'MORA'")
