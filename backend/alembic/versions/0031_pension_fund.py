"""Fondo pensione: movimenti e valori quota

Revision ID: 0031
Revises: 0030
Create Date: 2026-12-17
"""
import sqlalchemy as sa
from alembic import op

revision = "0031"
down_revision = "0030"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "pension_entries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("account_id", sa.Integer(), sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("compartment", sa.String(20), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("kind", sa.String(12), nullable=False),
        sa.Column("source", sa.String(10), nullable=True),
        sa.Column("quotas", sa.Float(), nullable=False),
        sa.Column("amount", sa.Float(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_pension_entries_account_id", "pension_entries", ["account_id"])
    op.create_table(
        "pension_quotes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("compartment", sa.String(20), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("value", sa.Float(), nullable=False),
        sa.Column("source", sa.String(6), nullable=False),
        sa.UniqueConstraint("compartment", "date", name="uq_pension_quotes_compartment_date"),
    )
    op.create_index("ix_pension_quotes_compartment", "pension_quotes", ["compartment"])


def downgrade() -> None:
    op.drop_table("pension_quotes")
    op.drop_table("pension_entries")
