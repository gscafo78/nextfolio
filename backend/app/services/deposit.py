"""Operazioni sul conto deposito.

Il saldo del conto (``account_balances``) è la somma **libera**; le somme vincolate stanno in
``deposit_locks`` e rientrano nel saldo a scadenza o allo svincolo.
"""
from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.account import Account, AccountType
from app.models.account_balance import AccountBalance
from app.models.deposit import DepositInterest, DepositLock, DepositRate, DepositSettings
from app.services.deposit_math import (
    ONE_DAY, Interest, accrue, lock_interest, period_end, periods, settlement, value_on,
)


class DepositError(ValueError):
    """Operazione non valida (messaggio per l'utente)."""


# ── Saldi ────────────────────────────────────────────────────────────────────


async def _rows(db: AsyncSession, account_id: int) -> list[AccountBalance]:
    return list((await db.execute(
        select(AccountBalance).where(AccountBalance.account_id == account_id).order_by(AccountBalance.date)
    )).scalars())


async def balance_series(db: AsyncSession, account_id: int) -> list[tuple[date, float]]:
    return [(r.date, r.balance) for r in await _rows(db, account_id)]


async def apply_delta(db: AsyncSession, account_id: int, d: date, delta: float) -> None:
    """Somma ``delta`` al saldo libero dalla data ``d``: crea il saldo del giorno e aggiorna i successivi."""
    rows = await _rows(db, account_id)
    if not any(r.date == d for r in rows):
        row = AccountBalance(account_id=account_id, date=d, balance=value_on([(r.date, r.balance) for r in rows], d))
        db.add(row)
        rows.append(row)
    for r in rows:
        if r.date >= d:
            r.balance = round(r.balance + delta, 2)
    await db.flush()


async def available_from(db: AsyncSession, account_id: int, d: date) -> float:
    """Quanto si può prelevare alla data ``d`` senza andare in negativo né allora né dopo."""
    series = await balance_series(db, account_id)
    return min([value_on(series, d)] + [b for when, b in series if when > d])


async def _require_funds(db: AsyncSession, account_id: int, d: date, amount: float) -> None:
    available = await available_from(db, account_id, d)
    if amount > available + 0.005:
        raise DepositError(f"Saldo libero insufficiente alla data: disponibili {available:.2f}")


def _not_future(d: date, today: date) -> None:
    if d > today:
        raise DepositError("La data non può essere futura")


# ── Configurazione ───────────────────────────────────────────────────────────


async def get_settings(db: AsyncSession, account_id: int, *, lock: bool = False) -> DepositSettings | None:
    stmt = select(DepositSettings).where(DepositSettings.account_id == account_id)
    if lock:                      # serializza accrediti e movimenti (API e worker)
        stmt = stmt.with_for_update()
    return (await db.execute(stmt)).scalar_one_or_none()


async def _require_settings(db: AsyncSession, account_id: int) -> DepositSettings:
    cfg = await get_settings(db, account_id, lock=True)
    if cfg is None:
        raise DepositError("Configura prima il conto deposito (tasso e periodicità)")
    return cfg


async def rate_series(db: AsyncSession, account_id: int) -> list[tuple[date, float]]:
    rows = (await db.execute(
        select(DepositRate).where(DepositRate.account_id == account_id).order_by(DepositRate.valid_from)
    )).scalars()
    return [(r.valid_from, r.annual_rate) for r in rows]


async def set_rate(db: AsyncSession, account_id: int, valid_from: date, annual_rate: float) -> None:
    row = (await db.execute(
        select(DepositRate).where(DepositRate.account_id == account_id, DepositRate.valid_from == valid_from)
    )).scalar_one_or_none()
    if row is None:
        db.add(DepositRate(account_id=account_id, valid_from=valid_from, annual_rate=annual_rate))
    else:
        row.annual_rate = annual_rate
    await db.flush()


async def delete_rate(db: AsyncSession, account_id: int, valid_from: date) -> float:
    """Elimina un tasso inserito per errore. I periodi già chiusi restano accreditati com'erano."""
    await get_settings(db, account_id, lock=True)
    await process_account(db, account_id)
    rows = list((await db.execute(select(DepositRate).where(DepositRate.account_id == account_id))).scalars())
    row = next((r for r in rows if r.valid_from == valid_from), None)
    if row is None:
        raise DepositError("Tasso non trovato")
    if len(rows) == 1:
        raise DepositError("È l'unico tasso del conto: modificalo invece di eliminarlo")
    await db.delete(row)
    await db.flush()
    return row.annual_rate


# ── Accredito interessi ──────────────────────────────────────────────────────


async def _entries(db: AsyncSession, account_id: int) -> list[DepositInterest]:
    return list((await db.execute(
        select(DepositInterest).where(DepositInterest.account_id == account_id)
        .order_by(DepositInterest.period_end, DepositInterest.id)
    )).scalars())


async def _locks(db: AsyncSession, account_id: int) -> list[DepositLock]:
    return list((await db.execute(
        select(DepositLock).where(DepositLock.account_id == account_id)
        .order_by(DepositLock.status, DepositLock.end_date, DepositLock.id)
    )).scalars())


def _next_start(initial: date, entries: list[DepositInterest], lock_id: int | None) -> date:
    """Primo giorno non ancora pagato: evita doppi accrediti anche se cambia la periodicità."""
    ends = [e.period_end for e in entries if e.lock_id == lock_id]
    return max(initial, max(ends) + ONE_DAY) if ends else initial


async def _credit(
    db: AsyncSession, account_id: int, lock_id: int | None, first: date, last: date,
    amounts: Interest, credited_on: date, *, suffix: str = "",
) -> None:
    owner = f"lock:{lock_id}" if lock_id else f"free:{account_id}"
    db.add(DepositInterest(
        account_id=account_id, lock_id=lock_id, key=f"{owner}:{last.isoformat()}{suffix}",
        period_start=first, period_end=last, gross=amounts.gross, tax=amounts.tax,
        stamp_duty=amounts.stamp_duty, net=amounts.net, credited_on=credited_on,
    ))
    await apply_delta(db, account_id, credited_on, amounts.net)


async def process_account(db: AsyncSession, account_id: int, today: date | None = None) -> int:
    """Accredita gli interessi dei periodi chiusi e restituisce i vincoli scaduti. Idempotente.

    Gli eventi si eseguono in ordine di data, così gli interessi liberi di un periodo tengono conto
    di vincoli rientrati e accrediti avvenuti durante il periodo stesso. Non fa commit.
    """
    today = today or date.today()
    cfg = await get_settings(db, account_id, lock=True)
    if cfg is None:
        return 0
    entries = await _entries(db, account_id)
    events: list[tuple] = []       # (data, ordine, tipo, vincolo, inizio, fine)

    for lk in await _locks(db, account_id):
        if lk.status != "ACTIVE":
            continue
        first = _next_start(lk.start_date, entries, lk.id)
        for a, b in periods(first, lk.end_date - ONE_DAY, lk.payout):
            if b + ONE_DAY <= today:
                events.append((b + ONE_DAY, 0, "lock", lk, a, b))
        if lk.end_date <= today:
            events.append((lk.end_date, 1, "mature", lk, None, None))

    first = _next_start(cfg.accrual_start, entries, None)
    for a, b in periods(first, today - ONE_DAY, cfg.frequency):
        if b == period_end(a, cfg.frequency):              # solo periodi conclusi
            events.append((b + ONE_DAY, 2, "free", None, a, b))

    rates = await rate_series(db, account_id)
    done = 0
    for when, _, kind, lk, a, b in sorted(events, key=lambda e: (e[0], e[1])):
        if kind == "mature":
            await apply_delta(db, account_id, when, lk.amount)
            lk.status, lk.closed_date = "MATURED", when
            done += 1
            continue
        if kind == "lock":
            amounts = lock_interest(lk.amount, lk.annual_rate, a, b, cfg.tax_rate, cfg.stamp_duty)
        else:
            amounts = accrue(await balance_series(db, account_id), rates, a, b, cfg.tax_rate, cfg.stamp_duty)
        if not amounts.empty:
            await _credit(db, account_id, lk.id if lk else None, a, b, amounts, when)
            done += 1
    await db.flush()
    return done


async def process_all(db: AsyncSession, today: date | None = None) -> int:
    ids = list((await db.execute(
        select(DepositSettings.account_id)
        .join(Account, Account.id == DepositSettings.account_id)
        .where(Account.type == AccountType.DEPOSIT)
    )).scalars())
    total = 0
    for account_id in ids:
        total += await process_account(db, account_id, today)
        await db.commit()
    return total


# ── Operazioni dell'utente ───────────────────────────────────────────────────


async def move(db: AsyncSession, account_id: int, amount: float, d: date, today: date | None = None) -> None:
    """Versamento (amount > 0) o prelievo (amount < 0)."""
    today = today or date.today()
    _not_future(d, today)
    if amount == 0:
        raise DepositError("L'importo non può essere zero")
    await get_settings(db, account_id, lock=True)
    await process_account(db, account_id, today)
    if amount < 0:
        await _require_funds(db, account_id, d, -amount)
    await apply_delta(db, account_id, d, amount)


async def create_lock(db: AsyncSession, account_id: int, data: dict, today: date | None = None) -> DepositLock:
    today = today or date.today()
    _not_future(data["start_date"], today)
    if data["end_date"] <= data["start_date"]:
        raise DepositError("La scadenza deve essere successiva alla data di inizio")
    await _require_settings(db, account_id)
    await process_account(db, account_id, today)
    await _require_funds(db, account_id, data["start_date"], data["amount"])
    lk = DepositLock(account_id=account_id, **data)
    db.add(lk)
    await db.flush()
    await apply_delta(db, account_id, lk.start_date, -lk.amount)
    await process_account(db, account_id, today)       # vincolo inserito a posteriori
    return lk


async def redeem_lock(db: AsyncSession, lk: DepositLock, d: date, today: date | None = None) -> None:
    """Svincolo anticipato: gli interessi si ricalcolano al tasso ridotto sull'intera durata."""
    today = today or date.today()
    _not_future(d, today)
    cfg = await _require_settings(db, lk.account_id)
    if lk.status != "ACTIVE":
        raise DepositError("Il vincolo è già chiuso")
    if not lk.redeemable:
        raise DepositError("Questo vincolo non è svincolabile prima della scadenza")
    if not lk.start_date <= d < lk.end_date:
        raise DepositError("La data di svincolo deve essere compresa fra l'inizio e la scadenza")
    await process_account(db, lk.account_id, d)        # periodi conclusi prima dello svincolo
    paid_rows = [e for e in await _entries(db, lk.account_id) if e.lock_id == lk.id]
    if any(e.credited_on > d for e in paid_rows):
        raise DepositError("Ci sono interessi già accreditati dopo questa data: scegli una data successiva")
    due = lock_interest(lk.amount, lk.early_rate, lk.start_date, d - ONE_DAY, cfg.tax_rate, cfg.stamp_duty)
    diff = settlement(due, [Interest(e.gross, e.tax, e.stamp_duty) for e in paid_rows])
    if not diff.empty:
        await _credit(db, lk.account_id, lk.id, lk.start_date, max(d - ONE_DAY, lk.start_date), diff, d,
                      suffix=":redeem")
    await apply_delta(db, lk.account_id, d, lk.amount)
    lk.status, lk.closed_date = "REDEEMED", d
    await db.flush()


async def delete_lock(db: AsyncSession, lk: DepositLock) -> None:
    """Annulla un vincolo inserito per errore (solo se non ha prodotto accrediti)."""
    await get_settings(db, lk.account_id, lock=True)
    if lk.status != "ACTIVE" or any(e.lock_id == lk.id for e in await _entries(db, lk.account_id)):
        raise DepositError("Il vincolo ha già prodotto accrediti o è chiuso: non si può eliminare")
    await apply_delta(db, lk.account_id, lk.start_date, lk.amount)
    await db.delete(lk)
    await db.flush()


async def active_locks(db: AsyncSession, user_id: int) -> dict[int, tuple[float, float]]:
    """account_id → (vincolato totale, di cui non svincolabile), nella valuta del conto."""
    rows = (await db.execute(
        select(DepositLock).join(Account, Account.id == DepositLock.account_id)
        .where(Account.user_id == user_id, DepositLock.status == "ACTIVE")
    )).scalars()
    out: dict[int, tuple[float, float]] = {}
    for lk in rows:
        total, strict = out.get(lk.account_id, (0.0, 0.0))
        out[lk.account_id] = (total + lk.amount, strict + (0.0 if lk.redeemable else lk.amount))
    return out


# ── Riepilogo per la pagina ──────────────────────────────────────────────────


async def overview(db: AsyncSession, account: Account, today: date | None = None) -> dict:
    today = today or date.today()
    cfg = await get_settings(db, account.id)
    series = await balance_series(db, account.id)
    rates = await rate_series(db, account.id)
    locks = await _locks(db, account.id)
    entries = await _entries(db, account.id)
    free = value_on(series, today)
    locked = sum(lk.amount for lk in locks if lk.status == "ACTIVE")
    accrued_gross = accrued_net = 0.0
    lock_rows = []
    for lk in locks:
        accrued = Interest()
        if cfg and lk.status == "ACTIVE":
            accrued = lock_interest(lk.amount, lk.annual_rate, _next_start(lk.start_date, entries, lk.id),
                                    min(today, lk.end_date - ONE_DAY), cfg.tax_rate, cfg.stamp_duty)
        accrued_gross += accrued.gross
        accrued_net += accrued.net
        lock_rows.append({
            "id": lk.id, "amount": lk.amount, "start_date": lk.start_date, "end_date": lk.end_date,
            "annual_rate": lk.annual_rate, "payout": lk.payout, "redeemable": lk.redeemable,
            "early_rate": lk.early_rate, "status": lk.status, "closed_date": lk.closed_date,
            "accrued_net": accrued.net,
            "paid_net": round(sum(e.net for e in entries if e.lock_id == lk.id), 2),
            "deletable": lk.status == "ACTIVE" and not any(e.lock_id == lk.id for e in entries),
        })
    if cfg:
        free_accrued = accrue(series, rates, _next_start(cfg.accrual_start, entries, None), today,
                              cfg.tax_rate, cfg.stamp_duty)
        accrued_gross += free_accrued.gross
        accrued_net += free_accrued.net
    return {
        "account_id": account.id, "name": account.name, "currency": account.currency,
        "free_balance": round(free, 2), "locked_balance": round(locked, 2), "total_balance": round(free + locked, 2),
        "settings": None if cfg is None else {
            "frequency": cfg.frequency, "tax_rate": cfg.tax_rate, "stamp_duty": cfg.stamp_duty,
            "accrual_start": cfg.accrual_start,
        },
        "current_rate": value_on(rates, today) if rates else None,
        "rates": [{"valid_from": d, "annual_rate": r} for d, r in reversed(rates)],
        "accrued_gross": round(accrued_gross, 2), "accrued_net": round(accrued_net, 2),
        "locks": lock_rows,
        "interests": [{
            "id": e.id, "lock_id": e.lock_id, "period_start": e.period_start, "period_end": e.period_end,
            "gross": e.gross, "tax": e.tax, "stamp_duty": e.stamp_duty, "net": e.net, "credited_on": e.credited_on,
        } for e in reversed(entries)],
    }
