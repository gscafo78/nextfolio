"""
Controllo del prezzo di una nuova transazione rispetto al mercato.

Un acquisto/vendita con un prezzo molto lontano dalla quotazione (errore di battitura, prezzo di un altro
titolo, quantità e prezzo calcolati male) falsa subito la performance: il giorno dell'operazione il titolo
viene valutato a mercato e la differenza diventa un guadagno o una perdita fittizi.

Se lo scostamento supera ``THRESHOLD`` si tiene il **controvalore** inserito (quantità × prezzo), si usa il
prezzo di mercato e si ricalcola la quantità. Il prezzo di riferimento è il prezzo live (se la data è oggi)
oppure la chiusura in ``price_history`` del giorno (o dell'ultimo giorno di borsa precedente, entro
``_MAX_GAP_DAYS``). Senza prezzo di riferimento la transazione resta com'è.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.asset import PriceHistory
from app.models.transaction import TransactionType
from app.schemas.transaction import TransactionCreate

THRESHOLD = 0.25          # scostamento relativo oltre il quale il prezzo si corregge
_MAX_GAP_DAYS = 5         # chiusura più vecchia accettata come riferimento (weekend, festivi)
_CHECKED_TYPES = (TransactionType.BUY, TransactionType.SELL)


@dataclass
class PriceCorrection:
    original_quantity: float
    original_price: float
    quantity: float
    price: float
    reference_price_eur: float
    deviation_pct: float

    def as_dict(self) -> dict:
        return asdict(self)


def plan_price_correction(
    tx_type: TransactionType,
    quantity: float,
    price: float,
    exchange_rate: float,
    reference_price_eur: float | None,
    threshold: float = THRESHOLD,
) -> PriceCorrection | None:
    """Correzione da applicare (funzione pura), o None se il prezzo è plausibile o non verificabile."""
    if tx_type not in _CHECKED_TYPES or not reference_price_eur or reference_price_eur <= 0:
        return None
    if price <= 0 or quantity <= 0 or exchange_rate <= 0:
        return None
    price_eur = price * exchange_rate
    deviation = price_eur / reference_price_eur - 1.0
    if abs(deviation) <= threshold:
        return None
    new_price = reference_price_eur / exchange_rate          # nella valuta della transazione
    new_quantity = round(quantity * price / new_price, 6)    # stesso controvalore
    if new_quantity <= 0:
        return None
    return PriceCorrection(
        original_quantity=quantity,
        original_price=price,
        quantity=new_quantity,
        price=round(new_price, 6),
        reference_price_eur=round(reference_price_eur, 6),
        deviation_pct=round(deviation * 100, 2),
    )


async def reference_price_eur(db: AsyncSession, asset_id: int, d: date) -> float | None:
    """Prezzo di mercato in EUR dell'asset alla data ``d``."""
    if d >= date.today():
        from app.services.market_data.updater import get_cached_price
        try:
            live = await get_cached_price(asset_id)
        except Exception:
            live = None
        if live and live.get("price"):
            return float(live["price"]) * float(live.get("exchange_rate") or 1.0)
    row = (await db.execute(
        select(PriceHistory.close)
        .where(
            PriceHistory.asset_id == asset_id,
            PriceHistory.date <= d,
            PriceHistory.date >= d - timedelta(days=_MAX_GAP_DAYS),
        )
        .order_by(PriceHistory.date.desc())
        .limit(1)
    )).scalar_one_or_none()
    if row is None or row != row or row <= 0:       # row != row → NaN
        return None
    return float(row)


def _note(c: PriceCorrection, currency: str) -> str:
    return (f"Prezzo corretto automaticamente: inserito {c.original_quantity:g} × {c.original_price:g} {currency} "
            f"({c.deviation_pct:+.1f}% dal mercato), registrato {c.quantity:g} × {c.price:g} {currency} "
            f"a parità di controvalore.")


async def check_and_correct(db: AsyncSession, data: TransactionCreate) -> tuple[TransactionCreate, PriceCorrection | None]:
    """Restituisce la transazione (eventualmente corretta) e la correzione applicata."""
    if data.type not in _CHECKED_TYPES:
        return data, None
    ref = await reference_price_eur(db, data.asset_id, data.date)
    c = plan_price_correction(data.type, data.quantity, data.price, data.exchange_rate, ref)
    if c is None:
        return data, None
    note = _note(c, data.price_currency)
    notes = f"{data.notes.strip()}\n{note}" if data.notes and data.notes.strip() else note
    return data.model_copy(update={"quantity": c.quantity, "price": c.price, "notes": notes}), c
