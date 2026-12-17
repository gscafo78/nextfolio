"""Conto deposito: calcoli puri e flusso completo via API (serve PostgreSQL)."""
import datetime as dt
import uuid
from contextlib import asynccontextmanager

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete as sa_delete

from app.core import database
from app.core.security import create_access_token, hash_password
from app.main import app
from app.models.account import Account
from app.models.user import User
from app.services import deposit as svc
from app.services.deposit_math import Interest, accrue, lock_interest, periods, settlement, value_on

D = dt.date


# ── Calcoli puri ─────────────────────────────────────────────────────────────


def test_value_on_is_step_function():
    s = [(D(2026, 1, 10), 100.0), (D(2026, 2, 1), 50.0)]
    assert value_on(s, D(2026, 1, 9)) == 0 and value_on(s, D(2026, 1, 31)) == 100 and value_on(s, D(2026, 2, 1)) == 50


def test_periods():
    assert periods(D(2026, 1, 15), D(2026, 3, 10), "MONTHLY") == [
        (D(2026, 1, 15), D(2026, 1, 31)), (D(2026, 2, 1), D(2026, 2, 28)), (D(2026, 3, 1), D(2026, 3, 10))]
    assert periods(D(2025, 7, 1), D(2026, 2, 1), "ANNUAL") == [
        (D(2025, 7, 1), D(2025, 12, 31)), (D(2026, 1, 1), D(2026, 2, 1))]
    assert periods(D(2026, 1, 1), D(2027, 5, 1), "AT_MATURITY") == [(D(2026, 1, 1), D(2027, 5, 1))]
    assert periods(D(2026, 2, 1), D(2026, 1, 1), "MONTHLY") == []


def test_full_year_with_tax_and_stamp_duty():
    i = accrue([(D(2025, 1, 1), 10_000)], [(D(2025, 1, 1), 0.03)], D(2025, 1, 1), D(2025, 12, 31), 0.26, True)
    assert (i.gross, i.tax, i.stamp_duty, i.net) == (300.0, 78.0, 20.0, 202.0)


def test_leap_year_is_act_365():
    i = accrue([(D(2028, 1, 1), 36_500)], [(D(2028, 1, 1), 0.01)], D(2028, 1, 1), D(2028, 12, 31), 0, False)
    assert i.gross == 366.0


def test_rate_change_and_balance_change_inside_period():
    bal = [(D(2026, 4, 1), 36_500.0), (D(2026, 4, 21), 0.0)]
    rates = [(D(2026, 1, 1), 0.01), (D(2026, 4, 11), 0.02)]
    assert accrue(bal, rates, D(2026, 4, 1), D(2026, 4, 30), 0, False).gross == 10 * 1 + 10 * 2


def test_settlement_claws_back_excess():
    paid = [Interest(30.0, 7.8, 2.0)]
    diff = settlement(lock_interest(36_500, 0.0, D(2026, 1, 1), D(2026, 1, 31), 0.26, False), paid)
    assert (diff.gross, diff.tax, diff.stamp_duty, diff.net) == (-30.0, -7.8, -2.0, -20.2)


# ── Flusso via API ───────────────────────────────────────────────────────────


@asynccontextmanager
async def session_ctx():
    """Client autenticato con un conto deposito nuovo (saltato senza database)."""
    sfx = uuid.uuid4().hex[:8]
    try:
        async with database.AsyncSessionLocal() as db:
            user = User(email=f"dep_{sfx}@test.nextfolio", password_hash=hash_password("x" * 12), name="Dep")
            db.add(user)
            await db.flush()
            account = Account(user_id=user.id, name="Deposito", type="DEPOSIT", currency="EUR")
            db.add(account)
            await db.commit()
            user_id, account_id = user.id, account.id
    except OSError as e:
        pytest.skip(f"Database non disponibile: {e}")
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            c.headers["Authorization"] = f"Bearer {create_access_token(str(user_id))}"
            try:
                yield c, account_id
            finally:
                async with database.AsyncSessionLocal() as db:
                    await db.execute(sa_delete(User).where(User.id == user_id))
                    await db.commit()


TODAY = dt.date.today()


def _ago(days: int) -> str:
    return (TODAY - dt.timedelta(days=days)).isoformat()


async def test_interest_is_credited_once_and_recovers_missed_periods():
    async with session_ctx() as (c, acc):
        start = (TODAY.replace(day=1) - dt.timedelta(days=33)).replace(day=1)       # due mesi interi fa
        r = await c.post(f"/api/v1/accounts/{acc}/balances", json={"balance": 36_500, "date": start.isoformat()})
        assert r.status_code == 201, r.text
        r = await c.put(f"/api/v1/deposits/{acc}/settings", json={
            "frequency": "MONTHLY", "annual_rate": 0.01, "stamp_duty": False, "tax_rate": 0.26,
            "accrual_start": start.isoformat()})
        assert r.status_code == 200, r.text
        body = r.json()
        assert len(body["interests"]) == 2                                          # recupero dei mesi persi
        first = body["interests"][-1]
        assert first["gross"] == (first_days := (dt.date.fromisoformat(first["period_end"]) - start).days + 1)
        assert first["net"] == round(first_days - round(first_days * 0.26, 2), 2)
        paid = sum(i["net"] for i in body["interests"])
        assert body["free_balance"] == pytest.approx(36_500 + paid)
        assert body["accrued_gross"] > 0

        async with database.AsyncSessionLocal() as db:                              # secondo giro del task
            assert await svc.process_account(db, acc) == 0
            await db.commit()
        # cambiare periodicità non ripaga i mesi già accreditati
        r = await c.put(f"/api/v1/deposits/{acc}/settings", json={"frequency": "ANNUAL", "stamp_duty": False})
        assert r.json()["free_balance"] == body["free_balance"]


async def test_lock_counts_as_cash_and_matures():
    async with session_ctx() as (c, acc):
        await c.put(f"/api/v1/deposits/{acc}/settings", json={"annual_rate": 0.0, "stamp_duty": False,
                                                              "accrual_start": TODAY.isoformat()})
        r = await c.post(f"/api/v1/deposits/{acc}/movements", json={"amount": 10_000, "date": _ago(200)})
        assert r.status_code == 200, r.text
        lock = {"amount": 4_000, "start_date": _ago(100), "end_date": (TODAY + dt.timedelta(days=265)).isoformat(),
                "annual_rate": 0.04}
        r = await c.post(f"/api/v1/deposits/{acc}/locks", json=lock)
        assert r.status_code == 201, r.text
        b = r.json()
        assert (b["free_balance"], b["locked_balance"], b["total_balance"]) == (6_000, 4_000, 10_000)
        assert b["locks"][0]["accrued_net"] > 0 and b["locks"][0]["deletable"]

        acc_row = next(a for a in (await c.get("/api/v1/accounts")).json() if a["id"] == acc)
        assert (acc_row["cash_balance"], acc_row["cash_locked"], acc_row["cash_balance_eur"]) == (6_000, 4_000, 10_000)
        assert (await c.get("/api/v1/portfolio/summary")).json()["cash_eur"] == 10_000
        assert (await c.delete(f"/api/v1/accounts/{acc}")).status_code == 409

        # prelievo oltre il saldo libero: rifiutato
        assert (await c.post(f"/api/v1/deposits/{acc}/movements", json={"amount": -6_001})).status_code == 400
        # non svincolabile
        lock_id = b["locks"][0]["id"]
        assert (await c.post(f"/api/v1/deposits/{acc}/locks/{lock_id}/redeem", json={})).status_code == 400
        # eliminazione di un vincolo errato: il capitale torna libero
        r = await c.delete(f"/api/v1/deposits/{acc}/locks/{lock_id}")
        assert (r.json()["free_balance"], r.json()["locked_balance"]) == (10_000, 0)

        # vincolo già scaduto inserito a posteriori: capitale e interessi netti rientrano
        r = await c.post(f"/api/v1/deposits/{acc}/locks", json={**lock, "end_date": _ago(27)})
        b = r.json()
        assert b["locks"][0]["status"] == "MATURED" and b["locked_balance"] == 0
        gross = round(4_000 * 0.04 * 73 / 365, 2)
        assert b["free_balance"] == pytest.approx(10_000 + gross - round(gross * 0.26, 2))


async def test_early_redemption_uses_reduced_rate():
    async with session_ctx() as (c, acc):
        await c.put(f"/api/v1/deposits/{acc}/settings", json={"annual_rate": 0.0, "stamp_duty": False})
        await c.post(f"/api/v1/deposits/{acc}/movements", json={"amount": 36_500, "date": _ago(120)})
        r = await c.post(f"/api/v1/deposits/{acc}/locks", json={
            "amount": 36_500, "start_date": _ago(100), "end_date": (TODAY + dt.timedelta(days=200)).isoformat(),
            "annual_rate": 0.04, "payout": "MONTHLY", "redeemable": True, "early_rate": 0.01})
        assert r.status_code == 201, r.text
        paid_before = sum(i["net"] for i in r.json()["interests"])
        assert paid_before > 0                                                      # mesi già chiusi
        r = await c.post(f"/api/v1/deposits/{acc}/locks/{r.json()['locks'][0]['id']}/redeem", json={})
        assert r.status_code == 200, r.text
        b = r.json()
        # in totale restano solo 100 giorni al tasso ridotto: 100 € lordi
        assert sum(i["gross"] for i in b["interests"]) == pytest.approx(100.0, abs=0.02)
        assert b["free_balance"] == pytest.approx(36_500 + 74.0, abs=0.05)
        assert b["locks"][0]["status"] == "REDEEMED" and b["locked_balance"] == 0


async def test_rate_history_valid_from_and_delete():
    async with session_ctx() as (c, acc):
        url = f"/api/v1/deposits/{acc}/settings"
        r = await c.put(url, json={"annual_rate": 0.03, "accrual_start": _ago(40), "stamp_duty": False})
        assert r.json()["rates"] == [{"valid_from": _ago(40), "annual_rate": 0.03}]
        r = await c.put(url, json={"annual_rate": 0.02, "rate_from": _ago(10), "stamp_duty": False})
        assert [x["valid_from"] for x in r.json()["rates"]] == [_ago(10), _ago(40)]
        assert r.json()["current_rate"] == 0.02
        # salvare senza cambiare tasso non aggiunge righe
        r = await c.put(url, json={"annual_rate": 0.02, "rate_from": TODAY.isoformat(), "stamp_duty": False})
        assert len(r.json()["rates"]) == 2
        # cambio annunciato in anticipo: il tasso di oggi non cambia
        future = (TODAY + dt.timedelta(days=30)).isoformat()
        r = await c.put(url, json={"annual_rate": 0.01, "rate_from": future, "stamp_duty": False})
        assert len(r.json()["rates"]) == 3 and r.json()["current_rate"] == 0.02
        for d in (future, _ago(10)):
            r = await c.delete(f"/api/v1/deposits/{acc}/rates/{d}")
            assert r.status_code == 200, r.text
        assert r.json()["current_rate"] == 0.03
        assert (await c.delete(f"/api/v1/deposits/{acc}/rates/{_ago(40)}")).status_code == 400
