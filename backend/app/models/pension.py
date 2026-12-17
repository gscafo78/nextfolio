"""Fondo pensione: movimenti in quote e valori quota dei comparti."""
from datetime import date, datetime, timezone

from sqlalchemy import Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class PensionEntry(Base):
    __tablename__ = "pension_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    compartment: Mapped[str] = mapped_column(String(20), nullable=False)
    date: Mapped[date] = mapped_column(Date, nullable=False)
    kind: Mapped[str] = mapped_column(String(12), nullable=False)        # CONTRIBUTION | WITHDRAWAL | SWITCH_IN | SWITCH_OUT | FEE | MORA
    source: Mapped[str | None] = mapped_column(String(10))               # EMPLOYEE | EMPLOYER | TFR | VOLUNTARY
    quotas: Mapped[float] = mapped_column(Float, nullable=False)         # sempre positive: il segno viene da kind
    amount: Mapped[float] = mapped_column(Float, nullable=False)         # EUR, sempre positivo
    # Ripartizione lorda del contributo e spese trattenute (0 se inserito a mano senza dettaglio)
    employee: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    employer: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    tfr: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    other: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    fees: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class PensionQuote(Base):
    __tablename__ = "pension_quotes"
    __table_args__ = (UniqueConstraint("compartment", "date", name="uq_pension_quotes_compartment_date"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    compartment: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    date: Mapped[date] = mapped_column(Date, nullable=False)             # ultimo giorno del mese
    value: Mapped[float] = mapped_column(Float, nullable=False)
    source: Mapped[str] = mapped_column(String(6), nullable=False, default="SITE")    # SITE | MANUAL
