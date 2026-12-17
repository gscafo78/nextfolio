"""Calcoli del conto deposito (funzioni pure, senza database).

Maturazione giornaliera ACT/365; periodi solari; accredito il giorno dopo la fine del periodo.
"""
from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, timedelta

STAMP_DUTY_RATE = 0.002
ONE_DAY = timedelta(days=1)


@dataclass(frozen=True)
class Interest:
    gross: float = 0.0
    tax: float = 0.0
    stamp_duty: float = 0.0

    @property
    def net(self) -> float:
        return round(self.gross - self.tax - self.stamp_duty, 2)

    @property
    def empty(self) -> bool:
        return not (self.gross or self.tax or self.stamp_duty)


def value_on(series: list[tuple[date, float]], d: date) -> float:
    """Valore in vigore alla data ``d`` in una serie (data, valore) ordinata; 0 prima della prima voce."""
    value = 0.0
    for when, v in series:
        if when > d:
            break
        value = v
    return value


def period_end(start: date, frequency: str) -> date:
    if frequency == "MONTHLY":
        return date(start.year, start.month, calendar.monthrange(start.year, start.month)[1])
    return date(start.year, 12, 31)


def periods(first: date, last: date, frequency: str) -> list[tuple[date, date]]:
    """Periodi fra ``first`` e ``last`` compresi. AT_MATURITY = un solo periodo."""
    if first > last:
        return []
    if frequency == "AT_MATURITY":
        return [(first, last)]
    out, start = [], first
    while start <= last:
        end = min(period_end(start, frequency), last)
        out.append((start, end))
        start = end + ONE_DAY
    return out


def accrue(
    balances: list[tuple[date, float]],
    rates: list[tuple[date, float]],
    first: date,
    last: date,
    tax_rate: float,
    stamp_duty: bool,
) -> Interest:
    """Interessi maturati da ``first`` a ``last`` compresi, giorno per giorno."""
    gross = duty = 0.0
    d = first
    while d <= last:
        balance = max(value_on(balances, d), 0.0)
        gross += balance * value_on(rates, d) / 365
        if stamp_duty:
            duty += balance * STAMP_DUTY_RATE / 365
        d += ONE_DAY
    gross = round(gross, 2)
    return Interest(gross, round(gross * tax_rate, 2), round(duty, 2))


def lock_interest(
    amount: float, rate: float, first: date, last: date, tax_rate: float, stamp_duty: bool,
) -> Interest:
    return accrue([(first, amount)], [(first, rate)], first, last, tax_rate, stamp_duty)


def settlement(due: Interest, paid: list[Interest]) -> Interest:
    """Conguaglio allo svincolo anticipato: spettante meno quanto già accreditato (può essere negativo)."""
    return Interest(
        round(due.gross - sum(p.gross for p in paid), 2),
        round(due.tax - sum(p.tax for p in paid), 2),
        round(due.stamp_duty - sum(p.stamp_duty for p in paid), 2),
    )
