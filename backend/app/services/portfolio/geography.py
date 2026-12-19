"""Allocazione geografica di un titolo."""
from app.services.tax.calculator import _IT_GOVT

_ITALY = [{"code": "IT", "name": "Italia", "weight": 1.0}]


def default_countries(asset) -> list[dict] | None:
    """Dato implicito: i titoli di Stato italiani (BTP, BOT, CCT…) sono 100% Italia."""
    kind = asset.type if isinstance(asset.type, str) else asset.type.value
    if kind != "BOND" or not (asset.isin or "").upper().startswith("IT"):
        return None
    if not _IT_GOVT.search(f"{asset.name or ''} {asset.symbol or ''}"):
        return None
    return [dict(c) for c in _ITALY]


def effective_countries(asset) -> list[dict] | None:
    """Override manuale, poi dati arricchiti, poi il dato implicito."""
    raw = asset.countries_override if asset.countries_override is not None else asset.countries
    return raw or default_countries(asset)
