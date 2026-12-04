"""Modifica transazione con cambio titolo, controllo del conto, lettura PDF via API (saltati senza DB)."""
import datetime
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete as sa_delete

from app.core.database import AsyncSessionLocal
from app.core.security import create_access_token, hash_password
from app.main import app
from app.models.account import Account
from app.models.asset import Asset
from app.models.transaction import Transaction
from app.models.user import User


@asynccontextmanager
async def _env():
    sfx = uuid.uuid4().hex[:8]
    try:
        async with AsyncSessionLocal() as db:
            u = User(email=f"ed_{sfx}@test.nextfolio", password_hash=hash_password("x" * 12), name="E")
            other = User(email=f"ed2_{sfx}@test.nextfolio", password_hash=hash_password("x" * 12), name="O")
            db.add_all([u, other]); await db.flush()
            acc = Account(user_id=u.id, name="Conto Scalable", broker="Scalable Capital", currency="EUR")
            acc_other = Account(user_id=other.id, name="Altro", currency="EUR")
            a1 = Asset(symbol=f"A{sfx}".upper(), name="Uno", type="ETF", exchange="MIL", currency="EUR", isin=f"IE{sfx.upper()}01")
            a2 = Asset(symbol=f"B{sfx}".upper(), name="Due", type="ETF", exchange="XETRA", currency="USD")
            db.add_all([acc, acc_other, a1, a2]); await db.flush()
            tx = Transaction(account_id=acc.id, asset_id=a1.id, type="BUY", date=datetime.date(2026, 12, 2),
                             quantity=2, price=100, price_currency="EUR", exchange_rate=1, fee=0)
            db.add(tx); await db.commit()
            ids = dict(u=u.id, o=other.id, acc=acc.id, acc_o=acc_other.id, a1=a1.id, a2=a2.id, tx=tx.id)
    except OSError as e:
        pytest.skip(f"Database non disponibile: {e}")
    h = {"Authorization": f"Bearer {create_access_token(str(ids['u']))}"}
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            yield c, h, ids
    finally:
        async with AsyncSessionLocal() as db:
            await db.execute(sa_delete(User).where(User.id.in_([ids["u"], ids["o"]])))
            await db.execute(sa_delete(Asset).where(Asset.id.in_([ids["a1"], ids["a2"]])))
            await db.commit()


async def test_update_changes_asset_and_currency():
    async with _env() as (c, h, ids):
        r = await c.put(f"/api/v1/transactions/{ids['tx']}", headers=h,
                        json={"asset_id": ids["a2"], "price_currency": "USD", "exchange_rate": 0.9})
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["asset_id"] == ids["a2"] and d["asset"]["name"] == "Due" and d["price_currency"] == "USD"


async def test_update_rejects_unknown_asset_and_foreign_account():
    async with _env() as (c, h, ids):
        assert (await c.put(f"/api/v1/transactions/{ids['tx']}", headers=h, json={"asset_id": 999999999})).status_code == 404
        assert (await c.put(f"/api/v1/transactions/{ids['tx']}", headers=h, json={"account_id": ids["acc_o"]})).status_code == 404


async def test_parse_pdf_rejects_non_pdf():
    async with _env() as (c, h, ids):
        r = await c.post("/api/v1/transactions/parse-pdf", headers=h, files={"file": ("x.pdf", b"ciao", "application/pdf")})
        assert r.status_code == 422


SAMPLE = Path(__file__).resolve().parents[2] / "import" / "files" / "2026-04-16-Contract-note-IE00B4L5Y983.pdf"


@pytest.mark.skipif(not SAMPLE.exists(), reason="PDF di esempio non presente")
async def test_parse_pdf_matches_account_by_broker():
    async with _env() as (c, h, ids):
        r = await c.post("/api/v1/transactions/parse-pdf", headers=h,
                         files={"file": (SAMPLE.name, SAMPLE.read_bytes(), "application/pdf")})
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["account_id"] == ids["acc"] and d["isin"] == "IE00B4L5Y983" and d["type"] == "BUY"
        assert d["quantity"] == 1.300108 and d["date"] == "2026-04-16"
