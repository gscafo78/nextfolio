"""
Campioni intraday (ogni 15 minuti) per il grafico "Oggi" della Dashboard.

I campioni vivono SOLO in Redis (hash ``intraday:{YYYY-MM-DD}:{asset_id}``, campo = slot "HH:MM",
valore = prezzo in EUR) con scadenza automatica: non vengono mai scritti in PostgreSQL.
La curva del portafoglio si ricostruisce al momento della richiesta con le quantità attuali.
"""

from __future__ import annotations

import datetime as dt
import logging
from zoneinfo import ZoneInfo

import redis.asyncio as aioredis

from app.core.config import settings

logger = logging.getLogger(__name__)

TZ = ZoneInfo("Europe/Rome")
SESSION_OPEN = dt.time(9, 0)
SESSION_CLOSE = dt.time(17, 30)
SLOT_MINUTES = 15               # default storico; l'intervallo reale è configurabile (vedi sotto)
ALLOWED_INTERVALS = (5, 10, 15, 30)
DEFAULT_INTERVAL = 5
SETTING_KEY = "intraday_interval_minutes"
_REDIS_INTERVAL_KEY = "settings:intraday_interval"
SAMPLE_TTL = 20 * 3600          # i dati spariscono da soli entro la sera/notte stessa


def _redis() -> aioredis.Redis:
    return aioredis.from_url(settings.REDIS_URL, decode_responses=True)


def _key(day: dt.date, asset_id: int) -> str:
    return f"intraday:{day.isoformat()}:{asset_id}"


def normalize_interval(value) -> int:
    try:
        v = int(value)
    except (TypeError, ValueError):
        return DEFAULT_INTERVAL
    return v if v in ALLOWED_INTERVALS else DEFAULT_INTERVAL


async def get_interval() -> int:
    """Intervallo di campionamento in minuti (copia in Redis dell'impostazione admin)."""
    try:
        async with _redis() as r:
            return normalize_interval(await r.get(_REDIS_INTERVAL_KEY))
    except Exception:
        return DEFAULT_INTERVAL


async def set_interval_cache(minutes: int) -> None:
    async with _redis() as r:
        await r.set(_REDIS_INTERVAL_KEY, str(normalize_interval(minutes)))


async def get_interval_db(db) -> int:
    """Legge l'impostazione admin dal DB e riallinea la copia in Redis."""
    from app.services.app_settings import get_setting
    minutes = normalize_interval(await get_setting(db, SETTING_KEY, str(DEFAULT_INTERVAL)))
    try:
        await set_interval_cache(minutes)
    except Exception:
        pass
    return minutes


def session_slots(interval: int = SLOT_MINUTES) -> list[str]:
    """Slot "HH:MM" dalle 09:00 alle 17:30 ogni ``interval`` minuti."""
    out, cur = [], dt.datetime.combine(dt.date(2000, 1, 1), SESSION_OPEN)
    end = dt.datetime.combine(dt.date(2000, 1, 1), SESSION_CLOSE)
    while cur <= end:
        out.append(cur.strftime("%H:%M"))
        cur += dt.timedelta(minutes=interval)
    return out


def slot_for(now: dt.datetime, interval: int = SLOT_MINUTES) -> str | None:
    """Slot di appartenenza di ``now`` (arrotondato per difetto all'intervallo, max 17:30),
    oppure None se fuori sessione (weekend, prima delle 09:00, dopo le 17:59)."""
    local = now.astimezone(TZ) if now.tzinfo else now.replace(tzinfo=TZ)
    if local.weekday() >= 5:
        return None
    t = local.time()
    if t < SESSION_OPEN or t >= dt.time(18, 0):
        return None
    total = local.hour * 60 + local.minute
    total = (total - SESSION_OPEN.hour * 60) // interval * interval + SESSION_OPEN.hour * 60
    slot = dt.time(total // 60, total % 60)
    if slot > SESSION_CLOSE:
        slot = SESSION_CLOSE
    return slot.strftime("%H:%M")


def today_rome(now: dt.datetime | None = None) -> dt.date:
    return (now.astimezone(TZ) if now else dt.datetime.now(TZ)).date()


# ── Redis ────────────────────────────────────────────────────────────────────


async def record_sample(asset_id: int, price_eur: float | None, now: dt.datetime | None = None) -> bool:
    """Registra il prezzo EUR nello slot corrente (l'ultimo scritto vince). False se fuori sessione."""
    if price_eur is None:
        return False
    now = now or dt.datetime.now(TZ)
    slot = slot_for(now, await get_interval())
    if slot is None:
        return False
    try:
        key = _key(today_rome(now), asset_id)
        async with _redis() as r:
            pipe = r.pipeline()
            pipe.hset(key, slot, repr(float(price_eur)))
            pipe.expire(key, SAMPLE_TTL)
            await pipe.execute()
        return True
    except Exception as e:  # il campionamento non deve mai far fallire l'aggiornamento prezzi
        logger.warning(f"[intraday] campione non registrato per asset {asset_id}: {e}")
        return False


async def get_samples(asset_ids: list[int], day: dt.date | None = None) -> dict[int, dict[str, float]]:
    """asset_id → {slot: prezzo EUR} per la giornata indicata."""
    if not asset_ids:
        return {}
    day = day or today_rome()
    async with _redis() as r:
        pipe = r.pipeline()
        for aid in asset_ids:
            pipe.hgetall(_key(day, aid))
        rows = await pipe.execute()
    return {aid: {s: float(v) for s, v in (row or {}).items()} for aid, row in zip(asset_ids, rows)}


# ── Ricostruzione serie (pura) ───────────────────────────────────────────────


def build_series(
    quantities: dict[int, float],
    samples: dict[int, dict[str, float]],
    current_eur: dict[int, float],
    prev_close_eur: dict[int, float],
    upto_slot: str | None = None,
    interval: int = SLOT_MINUTES,
) -> dict:
    """
    Valore del portafoglio per slot.

    - prezzo di un titolo in uno slot = ultimo campione con slot ≤ quello slot (forward-fill);
      se non c'è ancora un campione: prev_close (se il titolo ha campioni più tardi) oppure il
      prezzo corrente (titolo mai campionato, es. obbligazione illiquida → resta costante);
    - base = Σ qty × prev_close (chiusura precedente; per i titoli senza prev_close, prezzo corrente);
    - si emettono gli slot da 09:00 fino all'ultimo slot con almeno un campione (o ``upto_slot``).
    """
    slots = session_slots(interval)
    sampled = [s for aid in quantities for s in samples.get(aid, {})]
    if upto_slot is None and not sampled:
        last_idx = -1
    else:
        last = upto_slot or max(sampled)
        # ultimo slot ≤ al più recente campione (l'intervallo può essere cambiato nel corso della giornata)
        last_idx = max((i for i, sl in enumerate(slots) if sl <= last), default=-1)

    def price_at(aid: int, slot: str) -> float | None:
        own = samples.get(aid, {})
        known = [s for s in own if s <= slot]
        if known:
            return own[max(known)]
        if own:                                   # campioni solo più tardi → apertura = chiusura precedente
            return prev_close_eur.get(aid, own[min(own)])
        return current_eur.get(aid)

    base = 0.0
    for aid, q in quantities.items():
        p = prev_close_eur.get(aid, current_eur.get(aid))
        if p is not None:
            base += q * p

    points = []
    for slot in slots[: last_idx + 1]:
        value = 0.0
        for aid, q in quantities.items():
            p = price_at(aid, slot)
            if p is not None:
                value += q * p
        points.append({
            "time": slot,
            "value_eur": round(value, 2),
            "change_eur": round(value - base, 2),
            "change_pct": round((value - base) / base * 100, 4) if base > 0 else 0.0,
        })
    return {"base_value_eur": round(base, 2), "points": points}
