"""Valorizzazione del fondo pensione (funzioni pure)."""
from __future__ import annotations

from datetime import date

from app.services.deposit_math import value_on
from app.services.portfolio.xirr import xirr

_SIGN = {"CONTRIBUTION": 1, "SWITCH_IN": 1, "WITHDRAWAL": -1, "SWITCH_OUT": -1, "FEE": -1, "MORA": 1}
# Movimenti di sole quote: non sono denaro versato o ricevuto dall'aderente
_NO_MONEY = ("FEE", "MORA")
_SOURCES = (("employee", "EMPLOYEE"), ("employer", "EMPLOYER"), ("tfr", "TFR"), ("other", "OTHER"))


def gross(e) -> float:
    """Versato lordo di un contributo: la ripartizione dell'estratto conto se c'è (coincide al centesimo
    col riepilogo Cometa), altrimenti l'importo più le spese trattenute."""
    if e.kind != "CONTRIBUTION":
        return e.amount
    parts = sum(getattr(e, field, 0.0) for field, _ in _SOURCES)
    return parts or e.amount + getattr(e, "fees", 0.0)


def money(e) -> float:
    """Effetto sul versato netto (spese prelevate dalle quote e mora: nessuno)."""
    return 0.0 if e.kind in _NO_MONEY else _SIGN[e.kind] * gross(e)


def quotas_at(entries: list, compartment: str, d: date | None = None) -> float:
    return sum(_SIGN[e.kind] * e.quotas for e in entries
               if e.compartment == compartment and (d is None or e.date <= d))


def first_negative(entries: list, compartment: str) -> date | None:
    """Prima data in cui le quote del comparto risultano negative (movimenti incoerenti)."""
    for d in sorted({e.date for e in entries if e.compartment == compartment}):
        if quotas_at(entries, compartment, d) < -1e-6:
            return d
    return None


def summarize(entries: list, quotes: dict[str, list[tuple[date, float]]], today: date) -> dict:
    """``quotes``: comparto → [(data, valore)] in ordine. Gli switch non sono né versato né prelevato."""
    compartments = []
    for code in sorted({e.compartment for e in entries}):
        held = quotas_at(entries, code)
        series = quotes.get(code) or []
        quote_date, quote = series[-1] if series else (None, None)
        net = sum(money(e) for e in entries if e.compartment == code)
        compartments.append({
            "compartment": code, "quotas": round(held, 6), "quote": quote, "quote_date": quote_date,
            "value": round(held * quote, 2) if quote else None, "net_invested": round(net, 2),
        })

    paid = sum(gross(e) for e in entries if e.kind == "CONTRIBUTION")
    withdrawn = sum(e.amount for e in entries if e.kind == "WITHDRAWAL")
    # senza valore quota un comparto ancora posseduto rende il totale non calcolabile
    complete = all(c["value"] is not None or abs(c["quotas"]) < 1e-6 for c in compartments)
    value = sum(c["value"] or 0.0 for c in compartments)

    rate = None
    if complete and entries:
        flows = sorted(
            (e.date, -gross(e) if e.kind == "CONTRIBUTION" else e.amount)
            for e in entries if e.kind in ("CONTRIBUTION", "WITHDRAWAL")
        )
        if flows and value > 0:
            flows.append((max(today, flows[-1][0]), value))
        rate = xirr(flows)

    by_year: dict[int, dict[str, float]] = {}
    for e in entries:
        if e.kind == "CONTRIBUTION":
            year = by_year.setdefault(e.date.year, {})
            parts = {key: getattr(e, field, 0.0) for field, key in _SOURCES if getattr(e, field, 0.0)}
            for key, amount in (parts or {e.source or "VOLUNTARY": e.amount}).items():
                year[key] = round(year.get(key, 0.0) + amount, 2)

    return {
        "value": round(value, 2) if complete else None,
        "paid": round(paid, 2), "withdrawn": round(withdrawn, 2),
        "gain": round(value + withdrawn - paid, 2) if complete else None,
        "xirr_pct": rate,
        "compartments": compartments,
        "by_year": [{"year": y, "total": round(sum(v.values()), 2), "sources": v} for y, v in sorted(by_year.items(), reverse=True)],
        "history": history(entries, quotes),
    }


def history(entries: list, quotes: dict[str, list[tuple[date, float]]]) -> list[dict]:
    """Valore e versato netto a ogni fine mese per cui esiste un valore quota, dal primo movimento."""
    if not entries:
        return []
    first = min(e.date for e in entries)
    codes = {e.compartment for e in entries}
    out = []
    for d in sorted({d for c in codes for d, _ in quotes.get(c, []) if d >= first}):
        value = sum(quotas_at(entries, c, d) * value_on(quotes.get(c, []), d) for c in codes)
        invested = sum(money(e) for e in entries if e.date <= d)
        out.append({"date": d, "value": round(value, 2), "invested": round(invested, 2)})
    return out
