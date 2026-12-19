"""Allocazione geografica: i titoli di Stato italiani sono 100% Italia."""
import pytest

from app.models.asset import Asset
from app.services.portfolio.geography import effective_countries


def _asset(name, isin="IT0005415291", kind="BOND", **kw):
    return Asset(name=name, symbol=isin, isin=isin, type=kind, **kw)


@pytest.mark.parametrize("name", ["BTP FUT7/30 S-UP CUM", "BTP VAL10/28 S-U CUM", "Btp Tf 1,65% Dc30 Eur"])
def test_btp_defaults_to_italy(name):
    assert effective_countries(_asset(name)) == [{"code": "IT", "name": "Italia", "weight": 1.0}]


def test_manual_override_wins():
    override = [{"code": "FR", "name": "Francia", "weight": 1.0}]
    assert effective_countries(_asset("BTP x", countries_override=override)) == override


@pytest.mark.parametrize("asset", [
    _asset("Enel 4% 2030"),                                   # societaria italiana
    _asset("Bund 2,5% 2030", isin="DE0001102481"),
    _asset("BTP Italia ETF", kind="ETF"),
])
def test_no_default_for_other_assets(asset):
    assert effective_countries(asset) is None
