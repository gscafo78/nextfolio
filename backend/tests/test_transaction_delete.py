"""Cancellazione di una transazione via API (regressione: 500 per `.value` su tipo stringa)."""
import datetime
import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete as sa_delete, select

from app.core.database import AsyncSessionLocal
from app.core.security import create_access_token, hash_password
from app.main import app
from app.models.account import Account
from app.models.asset import Asset
from app.models.audit_log import AuditLog
from app.models.transaction import Transaction
from app.models.user import User


async def test_delete_transaction_returns_204_and_removes_row():
    sfx = uuid.uuid4().hex[:8]
    try:
        async with AsyncSessionLocal() as db:
            u = User(email=f"del_{sfx}@test.nextfolio", password_hash=hash_password("x" * 12), name="D")
            db.add(u); await db.flush()
            acc = Account(user_id=u.id, name="B", currency="EUR")
            a = Asset(symbol=f"D{sfx}".upper(), name="Del", type="ETF", exchange="MIL", currency="EUR")
            db.add_all([acc, a]); await db.flush()
            tx = Transaction(account_id=acc.id, asset_id=a.id, type="BUY", date=datetime.date(2026, 12, 2),
                             quantity=3.83, price=130.52, price_currency="EUR", exchange_rate=1, fee=0)
            db.add(tx); await db.commit()
            uid, aid, txid = u.id, a.id, tx.id
    except OSError as e:
        pytest.skip(f"Database non disponibile: {e}")
    try:
        h = {"Authorization": f"Bearer {create_access_token(str(uid))}"}
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            r = await c.delete(f"/api/v1/transactions/{txid}", headers=h)
            assert r.status_code == 204, r.text
            assert (await c.delete(f"/api/v1/transactions/{txid}", headers=h)).status_code == 404
        async with AsyncSessionLocal() as db:
            assert (await db.execute(select(Transaction).where(Transaction.id == txid))).scalar_one_or_none() is None
            log = (await db.execute(select(AuditLog).where(AuditLog.user_id == uid))).scalars().all()
            assert any((l.detail or {}).get("type") == "BUY" for l in log)
    finally:
        async with AsyncSessionLocal() as db:
            await db.execute(sa_delete(User).where(User.id == uid))
            await db.execute(sa_delete(Asset).where(Asset.id == aid))
            await db.commit()
