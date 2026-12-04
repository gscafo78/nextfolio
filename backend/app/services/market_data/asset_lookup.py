"""
Ricerca online dei dati di un titolo NON ancora presente, per precompilare «Crea nuovo asset».

Fonti (in cache Redis tramite ``external``):
- **Borsa Italiana** per ISIN italiani / obbligazioni (nome, mercato MOT/EuroTLX, valuta): Yahoo
  non conosce la maggior parte dei BTP;
- **Yahoo Finance** per ISIN, ticker o nome: tipo, borsa, valuta. Se Yahoo propone solo listini
  esteri si prova anche la quotazione di Milano (``TICKER.MI``) e la si mette per prima.

Restituisce candidati che l'utente sceglie e può modificare: nulla viene salvato qui.
"""
from __future__ import annotations

import asyncio
import logging
import re

from app.models.asset import AssetType, Exchange
from app.services.market_data import external

logger = logging.getLogger(__name__)

_ISIN = re.compile(r"^[A-Z]{2}[A-Z0-9]{9}\d$")
_BI_MARKETS = {"MOT": Exchange.MOT, "ETLX": Exchange.EUROTLX, "EUROTLX": Exchange.EUROTLX, "MTA": Exchange.MIL}
_EXCHANGE_ORDER = {Exchange.MIL.value: 0, Exchange.MOT.value: 0, Exchange.EUROTLX.value: 1, Exchange.XETRA.value: 2}
_MAX_QUOTES = 6


def is_isin(q: str) -> bool:
    return bool(_ISIN.match(q.strip().upper()))


async def _borsa_italiana(isin: str) -> dict | None:
    """Nome/mercato/valuta dalla scheda «dati completi» di Borsa Italiana (obbligazioni)."""
    import httpx
    from app.services.bonds.bi_enrichment import _BASE_URL, _HEADERS, _extract_cells
    try:
        async with httpx.AsyncClient(timeout=12, verify=False, follow_redirects=True) as c:
            r = await c.get(_BASE_URL, params={"isin": isin, "mic": "MOTX"}, headers=_HEADERS)
            r.raise_for_status()
    except Exception as e:
        logger.info("Borsa Italiana lookup %s non riuscito: %s", isin, e)
        return None
    cells = _extract_cells(r.text)
    name = cells.get("nome")
    if not name:
        return None
    market = (cells.get("mercato") or "MOT").upper().replace(" ", "")
    return {
        "source": "borsaitaliana",
        "isin": isin,
        "symbol": isin,
        "yahoo_ticker": None,
        "name": name,
        "type": AssetType.BOND.value,
        "exchange": _BI_MARKETS.get(market, Exchange.MOT).value,
        "exchange_label": cells.get("mercato") or "MOT",
        "currency": (cells.get("valuta di negoziazione") or "EUR").upper()[:3],
    }


async def _yahoo(q: str, isin: str | None) -> list[dict]:
    found = await external.search_yahoo(q, limit=8)
    symbols = [f["symbol"] for f in found]
    # quotazione di Milano non proposta dalla ricerca (es. EIMI.L → EIMI.MI)
    extra = []
    if not any(s.endswith(".MI") for s in symbols):
        for f in found:
            base = f["symbol"].split(".")[0]
            if f["type"] != AssetType.CRYPTO.value and f"{base}.MI" not in symbols:
                extra.append({**f, "symbol": f"{base}.MI", "exchange": Exchange.MIL.value, "exchange_label": "Milano"})
                symbols.append(f"{base}.MI")
    cands = (extra + found)[:_MAX_QUOTES]
    quotes = await asyncio.gather(*[external.quote_eur(c["symbol"]) for c in cands], return_exceptions=True)
    out = []
    for c, qt in zip(cands, quotes):
        if not isinstance(qt, dict):
            if c in extra:            # variante .MI ipotizzata ma inesistente
                continue
            qt = {}
        out.append({
            "source": "yahoo",
            "isin": isin,
            "symbol": isin or c["ticker"],
            "yahoo_ticker": c["symbol"],
            "name": c["name"],
            "type": c["type"],
            "exchange": c["exchange"],
            "exchange_label": c.get("exchange_label"),
            "currency": qt.get("currency"),
            "price": qt.get("price"),
        })
    return out


async def lookup_online(q: str) -> list[dict]:
    q = q.strip()
    isin = q.upper() if is_isin(q) else None
    tasks = [_yahoo(isin or q, isin)]
    if isin:
        tasks.append(_borsa_italiana(isin))
    res = await asyncio.gather(*tasks, return_exceptions=True)
    yahoo = res[0] if isinstance(res[0], list) else []
    bi = res[1] if len(res) > 1 and isinstance(res[1], dict) else None
    out = ([bi] if bi else []) + yahoo
    out.sort(key=lambda c: (_EXCHANGE_ORDER.get(c["exchange"], 3), c["currency"] is None))
    seen, uniq = set(), []
    for c in out:
        k = (c.get("yahoo_ticker"), c["exchange"], c["name"])
        if k not in seen:
            seen.add(k)
            uniq.append(c)
    return uniq
