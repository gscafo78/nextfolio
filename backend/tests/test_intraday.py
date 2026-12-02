"""Grafico intraday: slot, campionamento e ricostruzione serie (puri) + Redis (saltato senza Redis)."""
import datetime as dt

import pytest

from app.services.market_data import intraday as intr
from app.services.market_data.intraday import TZ, build_series, session_slots, slot_for


def at(h, m, day=2):  # 2 dicembre 2026 = mercoledì
    return dt.datetime(2026, 12, day, h, m, tzinfo=TZ)


def test_slots_cover_window_6_to_20():
    s = session_slots(15)
    assert s[0] == "06:00" and s[-1] == "20:00" and len(s) == 57


@pytest.mark.parametrize("now,exp", [
    (at(9, 0), "09:00"), (at(9, 14), "09:00"), (at(9, 15), "09:15"), (at(17, 45), "17:45"),
    (at(0, 3), None), (at(5, 59), None), (at(6, 0), "06:00"), (at(20, 0), "20:00"), (at(20, 1), None),
    (at(12, 0, day=5), "12:00"),  # sabato
])
def test_slot_for(now, exp):
    assert slot_for(now) == exp


def test_series_forward_fill_and_base():
    q = {1: 10, 2: 5}
    samples = {1: {"09:00": 101, "09:30": 103}, 2: {"09:15": 21}}
    pts = build_series(q, samples, {1: 103, 2: 21}, {1: 100, 2: 20})
    assert pts["base_value_eur"] == 10 * 100 + 5 * 20
    by = {p["time"]: p["value_eur"] for p in pts["points"]}
    assert list(by) == ["09:00", "09:15", "09:30"]
    assert by["09:00"] == 10 * 101 + 5 * 20          # titolo 2 senza campione → prev_close
    assert by["09:15"] == 10 * 101 + 5 * 21          # titolo 1 forward-fill
    assert by["09:30"] == 10 * 103 + 5 * 21
    assert pts["points"][-1]["change_eur"] == 10 * 103 + 5 * 21 - 1100


def test_never_sampled_asset_is_constant_and_no_samples_gives_no_points():
    assert build_series({1: 2}, {}, {1: 50}, {1: 49})["points"] == []
    pts = build_series({1: 2, 3: 1}, {1: {"09:00": 51}}, {1: 51, 3: 80}, {1: 49, 3: 79})
    assert pts["points"][0]["value_eur"] == 2 * 51 + 80          # bond mai campionato: prezzo corrente


def test_missing_prev_close_uses_current_for_base():
    pts = build_series({1: 1}, {1: {"09:00": 11}}, {1: 11}, {})
    assert pts["base_value_eur"] == 11 and pts["points"][0]["change_pct"] == 0.0


@pytest.mark.parametrize("interval,count,now,exp", [
    (5, 169, at(9, 12), "09:10"), (5, 169, at(17, 55), "17:55"),
    (10, 85, at(9, 29), "09:20"), (30, 29, at(9, 59), "09:30"), (30, 29, at(20, 0), "20:00"),
])
def test_configurable_interval(interval, count, now, exp):
    assert len(session_slots(interval)) == count
    assert slot_for(now, interval) == exp


def test_normalize_interval_and_series_with_5_min_slots():
    assert [intr.normalize_interval(v) for v in (5, "10", 7, None, "x", 60)] == [5, 10, 5, 5, 5, 5]
    pts = build_series({1: 1}, {1: {"09:00": 10, "09:05": 11, "09:10": 12}}, {1: 12}, {1: 10}, interval=5)
    assert [p["time"] for p in pts["points"]] == ["09:00", "09:05", "09:10"]
    # intervallo cambiato a metà giornata: campione a slot non più in griglia → non si perde
    pts = build_series({1: 1}, {1: {"09:00": 10, "09:05": 11}}, {1: 11}, {1: 10}, interval=15)
    assert [p["time"] for p in pts["points"]] == ["09:00"] and pts["points"][0]["value_eur"] == 10


def test_current_slot_after_close_and_before_open():
    assert intr.current_slot(at(21, 30), 5) == "20:00" and intr.current_slot(at(5, 0), 5) is None
    assert intr.current_slot(at(9, 12), 5) == "09:10"


def test_bars_resampled_and_anchored_to_current_price():
    import pandas as pd
    idx = pd.DatetimeIndex([f"2026-12-02 {h}" for h in ("09:00", "09:05", "09:10", "09:15", "09:20")], tz=TZ)
    idx = idx.append(pd.DatetimeIndex(["2026-12-01 09:00"], tz=TZ))          # giorno precedente: scartato
    df = pd.DataFrame({"Close": [100.0, 101.0, 102.0, 103.0, float("nan"), 50.0]}, index=idx)
    bars = intr._bars_from_df(df, dt.date(2026, 12, 2), 15)
    assert bars == {"09:00": 102.0, "09:15": 103.0}                           # ultimo close di ogni slot da 15'
    anchored = intr.anchor_bars(bars, 51.5)                                   # prezzo corrente = metà (altra valuta)
    assert anchored["09:15"] == pytest.approx(51.5) and anchored["09:00"] == pytest.approx(51.0)
    assert intr.anchor_bars(bars, None) == {} and intr.anchor_bars({}, 10) == {}


def test_series_extends_to_current_slot_with_forward_fill():
    pts = build_series({1: 1}, {1: {"09:00": 10}}, {1: 10}, {1: 9}, upto_slot="09:30")
    assert [p["time"] for p in pts["points"]] == ["09:00", "09:15", "09:30"]


async def test_redis_roundtrip_ttl_and_overwrite():
    import redis.asyncio as aioredis
    from app.core.config import settings
    aid = 987654
    try:
        await intr.set_interval_cache(15)
        assert await intr.record_sample(aid, 12.5, at(9, 7)) is True
        assert await intr.record_sample(aid, 13.0, at(9, 12)) is True       # stesso slot: vince l'ultimo
        assert await intr.record_sample(aid, 14.0, at(5, 50)) is False      # fuori finestra 06–20
        got = await intr.get_samples([aid], dt.date(2026, 12, 2))
        assert got[aid] == {"09:00": 13.0}
        r = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
        await r.delete("settings:intraday_interval")
        ttl = await r.ttl(f"intraday:2026-12-02:{aid}")
        await r.delete(f"intraday:2026-12-02:{aid}")
        await r.aclose()
        assert 0 < ttl <= intr.SAMPLE_TTL
    except OSError as e:
        pytest.skip(f"Redis non disponibile: {e}")


async def test_endpoint_builds_curve_and_writes_nothing_to_db():
    import uuid
    from httpx import ASGITransport, AsyncClient
    from sqlalchemy import delete, func, select
    import redis.asyncio as aioredis
    from app.core.config import settings
    from app.core.database import AsyncSessionLocal
    from app.core.security import create_access_token, hash_password
    from app.main import app
    from app.models.account import Account
    from app.models.asset import Asset, PriceHistory
    from app.models.transaction import Transaction
    from app.models.user import User

    sfx = uuid.uuid4().hex[:8]
    day = intr.today_rome()
    async with AsyncSessionLocal() as db:
        u = User(email=f"intr_{sfx}@test.nextfolio", password_hash=hash_password("x" * 12), name="I")
        db.add(u); await db.flush()
        acc = Account(user_id=u.id, name="B", currency="EUR")
        a = Asset(symbol=f"I{sfx}".upper(), name="Intra", type="STOCK", exchange="MIL", currency="EUR")
        db.add_all([acc, a]); await db.flush()
        db.add(Transaction(account_id=acc.id, asset_id=a.id, type="BUY", date=day - dt.timedelta(days=30),
                           quantity=10, price=100, price_currency="EUR", exchange_rate=1, fee=0))
        await db.commit()
        uid, aid = u.id, a.id
        before = (await db.execute(select(func.count()).select_from(PriceHistory))).scalar_one()
    r = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
    try:
        await r.hset(f"intraday:{day.isoformat()}:{aid}", mapping={"09:00": "101.0", "09:15": "102.5"})
        h = {"Authorization": f"Bearer {create_access_token(str(uid))}"}
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            d = (await c.get("/api/v1/portfolio/intraday", headers=h)).json()
        assert d["interval_minutes"] == 5                     # default
        assert [p["time"] for p in d["points"]][:4] == ["09:00", "09:05", "09:10", "09:15"]
        vals = [p["value_eur"] for p in d["points"]]
        assert vals[:4] == [1010.0, 1010.0, 1010.0, 1025.0] and set(vals[3:]) == {1025.0}   # forward-fill fino a ora
        async with AsyncSessionLocal() as db:
            assert (await db.execute(select(func.count()).select_from(PriceHistory))).scalar_one() == before
    except OSError as e:
        pytest.skip(f"Servizi non disponibili: {e}")
    finally:
        await r.delete(f"intraday:{day.isoformat()}:{aid}"); await r.aclose()
        async with AsyncSessionLocal() as db:
            await db.execute(delete(User).where(User.id == uid))
            await db.execute(delete(Asset).where(Asset.id == aid))
            await db.commit()
