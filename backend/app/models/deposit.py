"""Conto deposito: configurazione, tassi, somme vincolate e registro degli interessi."""
from datetime import date, datetime, timezone

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class DepositSettings(Base):
    __tablename__ = "deposit_settings"

    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True)
    frequency: Mapped[str] = mapped_column(String(10), nullable=False, default="ANNUAL")   # MONTHLY | ANNUAL
    tax_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.26)
    stamp_duty: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)        # bollo 0,20% a carico
    accrual_start: Mapped[date] = mapped_column(Date, nullable=False)


class DepositRate(Base):
    __tablename__ = "deposit_rates"
    __table_args__ = (UniqueConstraint("account_id", "valid_from", name="uq_deposit_rates_account_from"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    valid_from: Mapped[date] = mapped_column(Date, nullable=False)
    annual_rate: Mapped[float] = mapped_column(Float, nullable=False)                      # 0.03 = 3% lordo


class DepositLock(Base):
    __tablename__ = "deposit_locks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    annual_rate: Mapped[float] = mapped_column(Float, nullable=False)
    payout: Mapped[str] = mapped_column(String(12), nullable=False, default="AT_MATURITY")  # MONTHLY | ANNUAL | AT_MATURITY
    redeemable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    early_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="ACTIVE")       # ACTIVE | MATURED | REDEEMED
    closed_date: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class DepositInterest(Base):
    __tablename__ = "deposit_interest"
    __table_args__ = (UniqueConstraint("key", name="uq_deposit_interest_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    lock_id: Mapped[int | None] = mapped_column(ForeignKey("deposit_locks.id", ondelete="CASCADE"))
    key: Mapped[str] = mapped_column(String(60), nullable=False)      # impedisce il doppio accredito
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    gross: Mapped[float] = mapped_column(Float, nullable=False)
    tax: Mapped[float] = mapped_column(Float, nullable=False)
    stamp_duty: Mapped[float] = mapped_column(Float, nullable=False)
    net: Mapped[float] = mapped_column(Float, nullable=False)
    credited_on: Mapped[date] = mapped_column(Date, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
