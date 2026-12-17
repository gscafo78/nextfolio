"""Valori quota del Fondo Cometa, letti dalle pagine «Andamenti» del sito (tabella DATA | QUOTA | ANDP)."""
from __future__ import annotations

import calendar
import html
import logging
import re
from datetime import date

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.pension import PensionQuote

logger = logging.getLogger(__name__)

_BASE_URL = "https://www.cometafondo.it/andamenti"
# codice → (nome, percorso della pagina)
COMPARTMENTS: dict[str, tuple[str, str]] = {
    "REDDITO": ("Reddito", "reddito"),
    "CRESCITA": ("Crescita", "crescita"),
    "MONETARIO_PLUS": ("Monetario Plus", "monetario-plus"),
    "SICUREZZA": ("Sicurezza", "comparto-sicurezza"),
    "TFR_SILENTE": ("TFR Silente", "tfr-silente"),
}


def month_end(year: int, month: int) -> date:
    return date(year, month, calendar.monthrange(year, month)[1])


def _cells(row: str) -> list[str]:
    return [html.unescape(re.sub(r"<[^>]+>", "", c)).strip()
            for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, re.S | re.I)]


def parse_quotes(page: str) -> list[tuple[date, float]]:
    """(fine mese, valore quota) dalla prima tabella con colonne DATA e QUOTA; lista vuota se non c'è."""
    for table in re.findall(r"<table\b.*?</table>", page, re.S | re.I):
        rows = [_cells(r) for r in re.findall(r"<tr[^>]*>(.*?)</tr>", table, re.S | re.I)]
        if not rows or [c.upper() for c in rows[0][:2]] != ["DATA", "QUOTA"]:
            continue
        out: dict[date, float] = {}
        for row in rows[1:]:
            m = re.fullmatch(r"(\d{2})/(\d{4})", row[0]) if len(row) > 1 else None
            if not m or not 1 <= int(m[1]) <= 12:
                continue
            try:
                value = float(row[1].replace(".", "").replace(",", "."))
            except ValueError:
                continue
            if value > 0:
                out[month_end(int(m[2]), int(m[1]))] = value
        return sorted(out.items())
    return []


async def save_quotes(db: AsyncSession, compartment: str, quotes: list[tuple[date, float]], source: str) -> int:
    """Inserisce o aggiorna i valori quota; restituisce quanti sono nuovi o cambiati."""
    existing = {q.date: q for q in (await db.execute(
        select(PensionQuote).where(PensionQuote.compartment == compartment)
    )).scalars()}
    changed = 0
    for d, value in quotes:
        row = existing.get(d)
        if row is None:
            db.add(PensionQuote(compartment=compartment, date=d, value=value, source=source))
        elif row.value != value or row.source != source:
            row.value, row.source = value, source
        else:
            continue
        changed += 1
    await db.flush()
    return changed


async def refresh_quotes(db: AsyncSession) -> dict[str, int | None]:
    """Scarica tutti i comparti. Valore None = pagina non leggibile (i dati esistenti restano)."""
    out: dict[str, int | None] = {}
    async with httpx.AsyncClient(timeout=20, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0"}) as client:
        for code, (_, slug) in COMPARTMENTS.items():
            try:
                response = await client.get(f"{_BASE_URL}/{slug}/")
                response.raise_for_status()
                quotes = parse_quotes(response.text)
                if not quotes:
                    raise ValueError("tabella dei valori quota non trovata")
            except (httpx.HTTPError, ValueError) as e:
                logger.warning("Cometa %s: %s", code, e)
                out[code] = None
                continue
            out[code] = await save_quotes(db, code, quotes, "SITE")
    await db.commit()
    return out
