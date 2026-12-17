"""Conto deposito: configurazione, tassi, vincoli, interessi

Revision ID: 0030
Revises: 0029
Create Date: 2026-12-17
"""
import sqlalchemy as sa
from alembic import op

revision = "0030"
down_revision = "0029"
branch_labels = None
depends_on = None


def _account_fk(**kw):
    return sa.Column("account_id", sa.Integer(), sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, **kw)


def _created():
    return sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())


def upgrade() -> None:
    op.create_table(
        "deposit_settings",
        _account_fk(primary_key=True, autoincrement=False),
        sa.Column("frequency", sa.String(10), nullable=False),
        sa.Column("tax_rate", sa.Float(), nullable=False),
        sa.Column("stamp_duty", sa.Boolean(), nullable=False),
        sa.Column("accrual_start", sa.Date(), nullable=False),
    )
    op.create_table(
        "deposit_rates",
        sa.Column("id", sa.Integer(), primary_key=True),
        _account_fk(),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("annual_rate", sa.Float(), nullable=False),
        sa.UniqueConstraint("account_id", "valid_from", name="uq_deposit_rates_account_from"),
    )
    op.create_index("ix_deposit_rates_account_id", "deposit_rates", ["account_id"])
    op.create_table(
        "deposit_locks",
        sa.Column("id", sa.Integer(), primary_key=True),
        _account_fk(),
        sa.Column("amount", sa.Float(), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("annual_rate", sa.Float(), nullable=False),
        sa.Column("payout", sa.String(12), nullable=False),
        sa.Column("redeemable", sa.Boolean(), nullable=False),
        sa.Column("early_rate", sa.Float(), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("closed_date", sa.Date(), nullable=True),
        _created(),
    )
    op.create_index("ix_deposit_locks_account_id", "deposit_locks", ["account_id"])
    op.create_table(
        "deposit_interest",
        sa.Column("id", sa.Integer(), primary_key=True),
        _account_fk(),
        sa.Column("lock_id", sa.Integer(), sa.ForeignKey("deposit_locks.id", ondelete="CASCADE"), nullable=True),
        sa.Column("key", sa.String(60), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("gross", sa.Float(), nullable=False),
        sa.Column("tax", sa.Float(), nullable=False),
        sa.Column("stamp_duty", sa.Float(), nullable=False),
        sa.Column("net", sa.Float(), nullable=False),
        sa.Column("credited_on", sa.Date(), nullable=False),
        _created(),
        sa.UniqueConstraint("key", name="uq_deposit_interest_key"),
    )
    op.create_index("ix_deposit_interest_account_id", "deposit_interest", ["account_id"])


def downgrade() -> None:
    for table in ("deposit_interest", "deposit_locks", "deposit_rates", "deposit_settings"):
        op.drop_table(table)
