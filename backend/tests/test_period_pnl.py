"""P&L per posizione nel periodo: parte dalla data di acquisto, non dal primo prezzo disponibile."""
import datetime as dt
from types import SimpleNamespace as NS

import pytest

from app.models.transaction import TransactionType as T
from app.services.portfolio.period_pnl import position_period_pnl

D = dt.date


def tx(type_, d, q=0, p=0, fee=0):
    return NS(type=type_, date=d, quantity=q, price=p, exchange_rate=1.0, fee=fee)


def test_max_runs_from_purchase_with_income():
    txs = [tx(T.BUY, D(2025, 3, 1), 10, 100), tx(T.COUPON, D(2025, 9, 1), 1, 20)]
    pnl, pct = position_period_pnl(txs, 1100, None, None)
    assert pnl == pytest.approx(1100 - 1000 + 20) and pct == pytest.approx(12.0)


def test_max_counts_partial_sale():
    txs = [tx(T.BUY, D(2025, 3, 1), 10, 100), tx(T.SELL, D(2025, 6, 1), 4, 120)]
    pnl, pct = position_period_pnl(txs, 6 * 130, None, None)       # 6 quote rimaste
    assert pnl == pytest.approx(780 - 1000 + 480) and pct == pytest.approx(26.0)


def test_bought_during_period_ignores_prices_before_purchase():
    txs = [tx(T.BUY, D(2026, 11, 20), 10, 50)]
    pnl, pct = position_period_pnl(txs, 520, D(2026, 11, 1), 40)   # prezzo 40 a inizio mese: irrilevante
    assert pnl == pytest.approx(20) and pct == pytest.approx(4.0)


def test_held_before_period_uses_start_price_and_flows():
    txs = [tx(T.BUY, D(2025, 1, 10), 10, 80), tx(T.BUY, D(2026, 11, 15), 5, 100)]
    pnl, pct = position_period_pnl(txs, 15 * 105, D(2026, 11, 1), 90)
    assert pnl == pytest.approx(1575 - 900 - 500) and pct == pytest.approx(175 / 1400 * 100)


def test_missing_start_price_for_held_position_is_undetermined():
    assert position_period_pnl([tx(T.BUY, D(2025, 1, 10), 10, 80)], 900, D(2026, 11, 1), None) is None
