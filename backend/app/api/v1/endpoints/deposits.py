import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.account import Account, AccountType
from app.models.deposit import DepositLock
from app.models.user import User
from app.schemas.deposit import DepositSettingsIn, LockIn, MovementIn, RedeemIn
from app.services import deposit as svc
from app.services.account import get_account
from app.services.audit import DELETE_DEPOSIT_LOCK, DELETE_DEPOSIT_RATE, REDEEM_DEPOSIT_LOCK, log_action

router = APIRouter(prefix="/deposits", tags=["deposits"])


async def _deposit_account(db: AsyncSession, account_id: int, user: User) -> Account:
    account = await get_account(db, account_id, user.id)
    if not account or account.type != AccountType.DEPOSIT:
        raise HTTPException(404, "Conto deposito non trovato")
    return account


async def _lock(db: AsyncSession, account: Account, lock_id: int) -> DepositLock:
    lk = await db.get(DepositLock, lock_id)
    if not lk or lk.account_id != account.id:
        raise HTTPException(404, "Vincolo non trovato")
    return lk


async def _done(db: AsyncSession, account: Account) -> dict:
    await db.commit()
    return await svc.overview(db, account)


def _bad(e: svc.DepositError) -> HTTPException:
    return HTTPException(400, str(e))


@router.get("")
async def list_deposits(db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)):
    accounts = (await db.execute(
        select(Account).where(Account.user_id == current_user.id, Account.type == AccountType.DEPOSIT)
        .order_by(Account.name)
    )).scalars().all()
    return [await svc.overview(db, a) for a in accounts]


@router.put("/{account_id}/settings")
async def save_settings(
    account_id: int, body: DepositSettingsIn,
    db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user),
):
    account = await _deposit_account(db, account_id, current_user)
    today = datetime.date.today()
    cfg = await svc.get_settings(db, account.id, lock=True)
    if cfg is None:
        if body.annual_rate is None:
            raise HTTPException(400, "Indica il tasso lordo annuo")
        cfg = svc.DepositSettings(account_id=account.id, accrual_start=body.accrual_start or today)
        db.add(cfg)
    else:
        await svc.process_account(db, account.id)      # i periodi chiusi restano alle vecchie condizioni
        if body.accrual_start:
            cfg.accrual_start = body.accrual_start
    cfg.frequency, cfg.tax_rate, cfg.stamp_duty = body.frequency, body.tax_rate, body.stamp_duty
    if body.annual_rate is not None:
        rates = await svc.rate_series(db, account.id)
        start = body.rate_from or (today if rates else cfg.accrual_start)
        # si registra solo se cambia il tasso in vigore a quella data
        if not rates or body.annual_rate != svc.value_on(rates, start):
            await svc.set_rate(db, account.id, start, body.annual_rate)
    await db.flush()
    await svc.process_account(db, account.id)
    return await _done(db, account)


@router.delete("/{account_id}/rates/{valid_from}")
async def delete_rate(
    account_id: int, valid_from: datetime.date,
    db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user),
):
    account = await _deposit_account(db, account_id, current_user)
    try:
        rate = await svc.delete_rate(db, account.id, valid_from)
    except svc.DepositError as e:
        raise _bad(e)
    await log_action(db, user_id=current_user.id, action=DELETE_DEPOSIT_RATE, entity_type="deposit_rate",
                     entity_id=account.id, detail={"valid_from": valid_from.isoformat(), "rate": rate})
    return await _done(db, account)


@router.post("/{account_id}/movements")
async def movement(
    account_id: int, body: MovementIn,
    db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user),
):
    account = await _deposit_account(db, account_id, current_user)
    try:
        await svc.move(db, account.id, round(body.amount, 2), body.date or datetime.date.today())
    except svc.DepositError as e:
        raise _bad(e)
    return await _done(db, account)


@router.post("/{account_id}/locks", status_code=201)
async def create_lock(
    account_id: int, body: LockIn,
    db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user),
):
    account = await _deposit_account(db, account_id, current_user)
    try:
        await svc.create_lock(db, account.id, body.model_dump())
    except svc.DepositError as e:
        raise _bad(e)
    return await _done(db, account)


@router.post("/{account_id}/locks/{lock_id}/redeem")
async def redeem(
    account_id: int, lock_id: int, body: RedeemIn,
    db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user),
):
    account = await _deposit_account(db, account_id, current_user)
    lk = await _lock(db, account, lock_id)
    d = body.date or datetime.date.today()
    try:
        await svc.redeem_lock(db, lk, d)
    except svc.DepositError as e:
        raise _bad(e)
    await log_action(db, user_id=current_user.id, action=REDEEM_DEPOSIT_LOCK, entity_type="deposit_lock",
                     entity_id=lock_id, detail={"amount": lk.amount, "date": d.isoformat()})
    return await _done(db, account)


@router.delete("/{account_id}/locks/{lock_id}")
async def delete_lock(
    account_id: int, lock_id: int,
    db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user),
):
    account = await _deposit_account(db, account_id, current_user)
    lk = await _lock(db, account, lock_id)
    detail = {"amount": lk.amount, "start": lk.start_date.isoformat()}
    try:
        await svc.delete_lock(db, lk)
    except svc.DepositError as e:
        raise _bad(e)
    await log_action(db, user_id=current_user.id, action=DELETE_DEPOSIT_LOCK, entity_type="deposit_lock",
                     entity_id=lock_id, detail=detail)
    return await _done(db, account)
