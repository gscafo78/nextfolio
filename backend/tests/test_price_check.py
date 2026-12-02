"""Correzione automatica del prezzo di una nuova transazione lontano dal mercato."""
import pytest

from app.models.transaction import TransactionType as T
from app.services.price_check import plan_price_correction


def test_wrong_price_keeps_amount_and_uses_market_price():
    # caso reale: 500 € di MSCI World registrati a 40,587 invece di 130,52
    c = plan_price_correction(T.BUY, 12.319215, 40.587, 1.0, 130.52)
    assert c is not None
    assert c.price == pytest.approx(130.52)
    assert c.quantity == pytest.approx(3.830831, abs=1e-6)
    assert c.quantity * c.price == pytest.approx(500.0, abs=0.01)
    assert c.deviation_pct == pytest.approx(-68.9, abs=0.1)


def test_price_close_to_market_is_untouched():
    assert plan_price_correction(T.BUY, 3.83, 128.0, 1.0, 130.52) is None       # −2%
    assert plan_price_correction(T.SELL, 1, 160.0, 1.0, 130.52) is None         # +22,6% < soglia


def test_too_high_price_is_corrected_on_sell():
    c = plan_price_correction(T.SELL, 2, 300.0, 1.0, 130.0)
    assert c is not None and c.price == pytest.approx(130.0)
    assert c.quantity == pytest.approx(600 / 130, abs=1e-6)


def test_foreign_currency_uses_exchange_rate():
    # prezzo in USD con cambio 0,9: 100 USD = 90 EUR ≈ mercato 92 EUR → nessuna correzione
    assert plan_price_correction(T.BUY, 10, 100.0, 0.9, 92.0) is None
    # 40 USD = 36 EUR vs 92 EUR → prezzo riportato a 92/0,9 USD, controvalore in USD invariato
    c = plan_price_correction(T.BUY, 10, 40.0, 0.9, 92.0)
    assert c is not None and c.price == pytest.approx(92 / 0.9, rel=1e-6)
    assert c.quantity * c.price == pytest.approx(400.0, abs=0.01)


@pytest.mark.parametrize("tx_type", [T.DIVIDEND, T.COUPON, T.INTEREST, T.FEE])
def test_income_and_fees_are_not_checked(tx_type):
    assert plan_price_correction(tx_type, 20, 0.825, 1.0, 92.73) is None


def test_no_reference_price_means_no_correction():
    assert plan_price_correction(T.BUY, 10, 40.0, 1.0, None) is None
    assert plan_price_correction(T.BUY, 10, 40.0, 1.0, 0.0) is None
