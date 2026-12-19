"""Ricerca online dei dati di un nuovo titolo (fonti simulate, nessuna rete)."""
from datetime import date

import pytest

from app.services.market_data import asset_lookup as al


@pytest.fixture
def fake_sources(monkeypatch):
    search = {
        "IE00BKM4GZ66": [{"source": "yahoo", "asset_id": None, "symbol": "EIMI.L", "ticker": "EIMI",
                          "name": "iShares Core MSCI EM IMI UCITS ETF", "isin": None, "type": "ETF",
                          "exchange": "OTHER", "exchange_label": "LSE", "currency": None}],
        "IT0005619546": [],
    }
    quotes = {"EIMI.L": {"currency": "USD", "price": 40.1}, "EIMI.MI": {"currency": "EUR", "price": 45.2}}

    async def fake_search(q, limit=10):
        return search.get(q, [])

    async def fake_quote(sym):
        return quotes.get(sym)

    async def fake_bi(isin):
        if isin.startswith("IT"):
            return {"source": "borsaitaliana", "isin": isin, "symbol": isin, "yahoo_ticker": None,
                    "name": "Btp Fx 3.15% Nov31 Eur", "type": "BOND", "exchange": "MOT",
                    "exchange_label": "MOT", "currency": "EUR"}
        return None

    async def fake_history(isin, exchange, **kwargs):
        return []

    monkeypatch.setattr(al.borsa_italiana, "get_history", fake_history)
    monkeypatch.setattr(al.external, "search_yahoo", fake_search)
    monkeypatch.setattr(al.external, "quote_eur", fake_quote)
    monkeypatch.setattr(al, "_borsa_italiana", fake_bi)
    return quotes


async def test_etf_isin_prefers_milan_listing(fake_sources):
    out = await al.lookup_online("ie00bkm4gz66")
    assert [c["yahoo_ticker"] for c in out] == ["EIMI.MI", "EIMI.L"]
    first = out[0]
    assert first["exchange"] == "MIL" and first["currency"] == "EUR" and first["isin"] == "IE00BKM4GZ66"
    assert first["symbol"] == "IE00BKM4GZ66" and first["type"] == "ETF"


async def test_etf_listed_on_borsa_italiana_comes_first(fake_sources, monkeypatch):
    async def history(isin, exchange, **kwargs):
        return [{"date": date.today().isoformat(), "close": 45.3}]

    monkeypatch.setattr(al.borsa_italiana, "get_history", history)
    out = await al.lookup_online("IE00BKM4GZ66")
    first = out[0]
    assert first["source"] == "borsaitaliana" and first["yahoo_ticker"] is None
    assert first["exchange"] == "MIL" and first["type"] == "ETF" and first["price"] == 45.3
    assert [c["yahoo_ticker"] for c in out[1:]] == ["EIMI.MI", "EIMI.L"]


async def test_delisted_on_borsa_italiana_is_ignored(fake_sources, monkeypatch):
    async def history(isin, exchange, **kwargs):
        return [{"date": "2020-01-02", "close": 10.0}]

    monkeypatch.setattr(al.borsa_italiana, "get_history", history)
    out = await al.lookup_online("IE00BKM4GZ66")
    assert all(c["source"] == "yahoo" for c in out)


async def test_milan_variant_dropped_when_not_listed(fake_sources):
    del fake_sources["EIMI.MI"]
    out = await al.lookup_online("IE00BKM4GZ66")
    assert [c["yahoo_ticker"] for c in out] == ["EIMI.L"] and out[0]["currency"] == "USD"


async def test_italian_bond_from_borsa_italiana(fake_sources):
    out = await al.lookup_online("IT0005619546")
    assert len(out) == 1 and out[0]["type"] == "BOND" and out[0]["exchange"] == "MOT"
    assert out[0]["name"] == "Btp Fx 3.15% Nov31 Eur" and out[0]["currency"] == "EUR"


async def test_nothing_found(fake_sources):
    assert await al.lookup_online("zzzz") == []
