"""
P&L di una singola posizione in un periodo (colonne «Variazione/Performance» della Dashboard).

Il periodo parte dalla chiusura di ``start`` oppure, se il titolo è stato comprato dopo (o il
periodo è «max»), dalla **data di acquisto**: il valore di partenza è 0 e il capitale versato conta
come flusso. Non si usano mai i prezzi precedenti all'acquisto.

    P&L = valore finale − valore iniziale − acquisti + vendite + proventi
    %   = P&L / (valore iniziale + acquisti)       (capitale impiegato nel periodo)
"""
from __future__ import annotations

from datetime import date

from app.models.transaction import TransactionType

_INCOME = (TransactionType.DIVIDEND, TransactionType.COUPON, TransactionType.INTEREST)


def position_period_pnl(
    txs: list,
    value_now: float,
    start: date | None,
    start_price_eur: float | None,
) -> tuple[float, float | None] | None:
    """
    ``txs``: transazioni del solo asset. ``start``: chiusura di inizio periodo (None = max →
    dalla data di acquisto). ``start_price_eur``: ultimo prezzo ≤ start (EUR).
    Ritorna (pnl_eur, pnl_pct) oppure None se il valore iniziale non è determinabile
    (titolo già detenuto a inizio periodo ma senza prezzo storico).
    """
    qty_start = 0.0
    buys = sells = income = 0.0
    for tx in txs:
        amount = tx.quantity * tx.price * tx.exchange_rate
        before = start is not None and tx.date <= start
        if tx.type == TransactionType.BUY:
            if before:
                qty_start += tx.quantity
            else:
                buys += amount + tx.fee
        elif tx.type == TransactionType.SELL:
            if before:
                qty_start -= tx.quantity
            else:
                sells += amount - tx.fee
        elif not before and tx.type in _INCOME:
            income += amount - tx.fee
        elif not before and tx.type == TransactionType.FEE:
            income -= amount + tx.fee

    value_start = 0.0
    if qty_start > 1e-9:
        if not start_price_eur or start_price_eur <= 0:
            return None
        value_start = qty_start * start_price_eur

    pnl = value_now - value_start - buys + sells + income
    base = value_start + buys
    return pnl, (pnl / base * 100 if base > 0 else None)
