"""Registrazione automatica delle cedole (regressione: `currency` non esiste su Transaction)."""
import datetime
import uuid

import pytest
from sqlalchemy import delete as sa_delete, select

from app.core.database import AsyncSessionLocal
from app.models.account import Account
from app.models.asset import Asset
from app.models.bond_detail import BondDetail
from app.models.transaction import Transaction
from app.models.user import User
from app.tasks.coupons import _process_due_coupons


async def test_due_coupon_is_auto_registered_once():
    sfx = uuid.uuid4().hex[:8]
    today = datetime.date.today()
    try:
        async with AsyncSessionLocal() as db:
            u = User(email=f"cpn_{sfx}@test.nextfolio", password_hash="x", name="C")
            db.add(u); await db.flush()
            acc = Account(user_id=u.id, name="B", currency="EUR", coupon_auto_register=True)
            a = Asset(symbol=f"C{sfx}".upper(), name="Btp", type="BOND", exchange="MOT", currency="EUR")
            db.add_all([acc, a]); await db.flush()
            db.add(BondDetail(asset_id=a.id, face_value=100, coupon_rate=0.026,
                              coupon_frequency="QUARTERLY", first_coupon_date=today))
            db.add(Transaction(account_id=acc.id, asset_id=a.id, type="BUY",
                               date=today - datetime.timedelta(days=90), quantity=400, price=100))
            await db.commit()
            uid, acc_id, aid = u.id, acc.id, a.id
    except OSError as e:
        pytest.skip(f"Database non disponibile: {e}")
    try:
        await _process_due_coupons()
        await _process_due_coupons()  # seconda esecuzione: nessun doppione
        async with AsyncSessionLocal() as db:
            coupons = (await db.execute(
                select(Transaction).where(Transaction.asset_id == aid, Transaction.type == "COUPON")
            )).scalars().all()
        assert [(c.account_id, c.date, c.quantity, c.price) for c in coupons] == [(acc_id, today, 400, 0.65)]
        assert (coupons[0].price_currency, coupons[0].fee_currency) == ("EUR", "EUR")
    finally:
        async with AsyncSessionLocal() as db:
            await db.execute(sa_delete(User).where(User.id == uid))
            await db.execute(sa_delete(Asset).where(Asset.id == aid))
            await db.commit()
