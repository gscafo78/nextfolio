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
SESSION_OPEN = dt.time(6, 0)      # finestra del grafico «Oggi»: 06:00 → 20:00 (Europe/Rome)
SESSION_CLOSE = dt.time(20, 0)
SLOT_MINUTES = 15               # default storico; l'intervallo reale è configurabile (vedi sotto)
ALLOWED_INTERVALS = (5, 10, 15, 30)
DEFAULT_INTERVAL = 5
SETTING_KEY = "intraday_interval_minutes"
_REDIS_INTERVAL_KEY = "settings:intraday_interval"
SAMPLE_TTL = 36 * 3600          # la chiave è per giorno: scade da sola entro la mattina dopo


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
    """Slot "HH:MM" da 06:00 a 20:00 ogni ``interval`` minuti."""
    out, cur = [], dt.datetime.combine(dt.date(2000, 1, 1), SESSION_OPEN)
    end = dt.datetime.combine(dt.date(2000, 1, 1), SESSION_CLOSE)
    while cur <= end:
        out.append(cur.strftime("%H:%M"))
        cur += dt.timedelta(minutes=interval)
    return out


def slot_for(now: dt.datetime, interval: int = SLOT_MINUTES) -> str | None:
    """Slot di ``now`` (arrotondato per difetto all'intervallo); None fuori dalla finestra 06:00–20:00."""
    local = now.astimezone(TZ) if now.tzinfo else now.replace(tzinfo=TZ)
    t = local.time()
    if t < SESSION_OPEN or t > SESSION_CLOSE:
        return None
    base = SESSION_OPEN.hour * 60
    total = base + ((local.hour * 60 + local.minute) - base) // interval * interval
    return f"{total // 60:02d}:{total % 60:02d}"


def current_slot(now: dt.datetime, interval: int) -> str | None:
    """Ultimo slot disponibile ora: dopo le 20:00 resta l'ultimo della finestra, prima delle 06:00 None."""
    local = now.astimezone(TZ) if now.tzinfo else now.replace(tzinfo=TZ)
    if local.time() > SESSION_CLOSE:
        return session_slots(interval)[-1]
    return slot_for(now, interval)


def today_rome(now: dt.datetime | None = None) -> dt.date:
    return (now.astimezone(TZ) if now else dt.datetime.now(TZ)).date()


# ── Redis ────────────────────────────────────────────────────────────────────


async def record_sample(asset_id: int, price_eur: float | None, now: dt.datetime | None = None) -> bool:
    """Registra il prezzo EUR nello slot corrente (l'ultimo scritto vince). """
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
    - si emettono gli slot dal primo campione fino a ``upto_slot`` (ora corrente) o, se assente, all'ultimo campione;
      senza alcun campione la serie è vuota.
    """
    slots = session_slots(interval)
    sampled = [s for aid in quantities for s in samples.get(aid, {})]
    if not sampled:
        first_idx, last_idx = 0, -1
    else:
        # dal primo campione fino a ``upto_slot`` (ora corrente) o all'ultimo campione
        last = max([*sampled, upto_slot] if upto_slot else sampled)
        # l'intervallo può essere cambiato nel corso della giornata: si usano gli slot della griglia attuale
        first_idx = max((i for i, sl in enumerate(slots) if sl <= min(sampled)), default=0)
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
    for slot in slots[first_idx : last_idx + 1]:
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


# ── Barre intraday da Yahoo (lette alla richiesta, cache Redis breve) ─────────

_BARS_TTL = 270                  # ~4,5 min: più utenti/ricariche condividono la stessa lettura
_TICKER_TTL = 7 * 86400
_NO_TICKER_TTL = 6 * 3600        # titoli senza dati intraday (es. BTP): non si riprova a ogni richiesta
_FETCH_TIMEOUT = 8


def _ticker_candidates(asset) -> list[str]:
    from app.services.market_data.yahoo import _ticker
    out = []
    if asset.yahoo_ticker:
        out.append(asset.yahoo_ticker)
    out.append(_ticker(asset.symbol, asset.exchange))
    return out


def _bars_from_df(df, day: dt.date, interval: int) -> dict[str, float]:
    """DataFrame yfinance (barre da 5 min) → {slot: ultimo close dello slot} per il giorno indicato."""
    out: dict[str, float] = {}
    if df is None or len(df) == 0:
        return out
    for ts, close in zip(df.index, df["Close"]):
        local = ts.tz_convert(TZ) if getattr(ts, "tzinfo", None) else ts.replace(tzinfo=TZ)
        if local.date() != day or close != close:      # close != close → NaN
            continue
        slot = slot_for(local, interval)
        if slot is not None:
            out[slot] = float(close)                  # le barre sono in ordine: l'ultima dello slot vince
    return out


def _yahoo_history_5m(ticker: str):
    import yfinance as yf
    return yf.Ticker(ticker).history(period="1d", interval="5m")


async def _fetch_asset_bars(asset, day: dt.date, interval: int) -> dict[str, float]:
    """Barre di oggi in valuta nativa di Yahoo ({} se il titolo non ha dati intraday)."""
    import asyncio
    import json
    key = f"intraday:bars:{day.isoformat()}:{asset.id}:{interval}"
    async with _redis() as r:
        cached = await r.get(key)
        if cached is not None:
            return json.loads(cached)
        if await r.get(f"intraday:noticker:{asset.id}"):
            return {}
        known = await r.get(f"intraday:ticker:{asset.id}")
    cands = [known] if known else _ticker_candidates(asset)
    if not known and asset.isin and not asset.yahoo_ticker:
        from app.services.market_data.yahoo import _is_isin_like, resolve_ticker_by_isin
        try:
            found = await resolve_ticker_by_isin(asset.isin)
            if found and not _is_isin_like(found):
                cands.append(found)
        except Exception:
            pass
    bars: dict[str, float] = {}
    used = None
    for t in dict.fromkeys(cands):
        try:
            df = await asyncio.wait_for(asyncio.to_thread(_yahoo_history_5m, t), _FETCH_TIMEOUT)
            bars = _bars_from_df(df, day, interval)
        except Exception as e:
            logger.debug(f"[intraday] {asset.symbol} {t}: {e}")
            bars = {}
        if bars:
            used = t
            break
    async with _redis() as r:
        if used:
            await r.setex(f"intraday:ticker:{asset.id}", _TICKER_TTL, used)
            await r.setex(key, _BARS_TTL, json.dumps(bars))
        elif not known:
            await r.setex(f"intraday:noticker:{asset.id}", _NO_TICKER_TTL, "1")
        else:
            await r.setex(key, _BARS_TTL, json.dumps({}))      # mercato chiuso/festivo: riprova fra poco
    return bars


def anchor_bars(bars: dict[str, float], current_eur: float | None) -> dict[str, float]:
    """Yahoo dà la *forma* della giornata: la scala si ancora al prezzo EUR corrente dell'app
    (evita differenze di valuta/quotazione fra fonti; l'ultimo punto coincide col prezzo reale)."""
    if not bars or not current_eur:
        return {}
    last = bars[max(bars)]
    if last <= 0:
        return {}
    k = current_eur / last
    return {slot: p * k for slot, p in bars.items()}


async def get_day_bars(assets: list, current_eur: dict[int, float], day: dt.date, interval: int) -> dict[int, dict[str, float]]:
    """asset_id → {slot: prezzo EUR} da Yahoo per i titoli non crypto (in parallelo, errori ignorati)."""
    import asyncio
    sem = asyncio.Semaphore(6)

    async def one(a):
        async with sem:
            try:
                return a.id, anchor_bars(await _fetch_asset_bars(a, day, interval), current_eur.get(a.id))
            except Exception as e:
                logger.warning(f"[intraday] barre non disponibili per {a.symbol}: {e}")
                return a.id, {}

    from app.models.asset import AssetType
    res = await asyncio.gather(*[one(a) for a in assets if a.type != AssetType.CRYPTO])
    return {aid: b for aid, b in res if b}
