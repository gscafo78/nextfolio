"""Accesso ai dati del fondo pensione."""
from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.account import Account, AccountType
from app.models.pension import PensionEntry, PensionQuote
from app.services.pension.valuation import summarize


async def user_entries(db: AsyncSession, user_id: int) -> list[PensionEntry]:
    return list((await db.execute(
        select(PensionEntry).join(Account, Account.id == PensionEntry.account_id)
        .where(Account.user_id == user_id, Account.type == AccountType.PENSION)
        .order_by(PensionEntry.date, PensionEntry.id)
    )).scalars())


async def quote_series(db: AsyncSession, compartments: set[str]) -> dict[str, list[tuple[date, float]]]:
    out: dict[str, list[tuple[date, float]]] = {}
    if compartments:
        rows = (await db.execute(
            select(PensionQuote).where(PensionQuote.compartment.in_(compartments)).order_by(PensionQuote.date)
        )).scalars()
        for q in rows:
            out.setdefault(q.compartment, []).append((q.date, q.value))
    return out


async def pension_total_eur(db: AsyncSession, user_id: int) -> float:
    """Controvalore del fondo pensione per il patrimonio netto (0 se non valorizzabile)."""
    entries = await user_entries(db, user_id)
    if not entries:
        return 0.0
    quotes = await quote_series(db, {e.compartment for e in entries})
    return summarize(entries, quotes, date.today())["value"] or 0.0
