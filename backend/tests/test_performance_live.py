"""Punto di oggi valutato ai prezzi live (compute_performance(live_eur=...))."""
from datetime import date
from types import SimpleNamespace

from app.models.transaction import TransactionType as TT
from app.services.portfolio.performance import compute_performance

THU, FRI, SAT = date(2026, 12, 3), date(2026, 12, 4), date(2026, 12, 5)


def _tx(i, asset_id, d, qty, price):
    return SimpleNamespace(id=i, asset_id=asset_id, type=TT.BUY, date=d,
                           quantity=qty, price=price, exchange_rate=1.0, fee=0.0)


TXS = [_tx(1, 1, date(2026, 12, 1), 10, 100.0), _tx(2, 2, date(2026, 12, 2), 5, 40.0)]
PRICES = {1: {date(2026, 12, 1): 100.0, date(2026, 12, 2): 102.0, THU: 104.0}}  # asset 2 senza storico


def test_without_live_today_uses_last_close_and_cost():
    r = compute_performance(TXS, PRICES, "max", today=FRI)
    assert r.end_value_eur == 10 * 104.0 + 5 * 40.0


def test_live_prices_value_today_point():
    r = compute_performance(TXS, PRICES, "max", today=FRI, live_eur={1: 103.0, 2: 41.0})
    assert r.series[-1].date == FRI
    assert r.end_value_eur == 10 * 103.0 + 5 * 41.0
    assert r.pnl_eur == round(10 * 103.0 + 5 * 41.0 - 1200.0, 2)
    # rendimento di oggi rispetto al close di ieri (asset 2 valutato al costo fino a ieri)
    assert abs(r.series[-1].daily_return_pct - ((1030 + 205) / (1040 + 200) - 1) * 100) < 1e-4


def test_live_prices_do_not_mutate_input():
    compute_performance(TXS, PRICES, "max", today=FRI, live_eur={1: 103.0})
    assert FRI not in PRICES[1]


def test_live_prices_ignored_on_weekend():
    r = compute_performance(TXS, PRICES, "max", today=SAT, live_eur={1: 103.0, 2: 41.0})
    assert r.end_value_eur == 10 * 104.0 + 5 * 40.0


def test_live_prices_ignored_for_past_periods():
    r = compute_performance(TXS, PRICES, "2025", today=FRI, live_eur={1: 103.0})
    assert all(p.date.year == 2025 for p in r.series)
