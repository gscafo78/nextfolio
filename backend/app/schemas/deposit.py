import datetime
from typing import Literal

from pydantic import BaseModel, Field


class DepositSettingsIn(BaseModel):
    frequency: Literal["MONTHLY", "ANNUAL"] = "ANNUAL"
    tax_rate: float = Field(0.26, ge=0, le=1)
    stamp_duty: bool = True
    accrual_start: datetime.date | None = None      # default: oggi
    annual_rate: float | None = Field(None, ge=0, le=1, description="Tasso lordo annuo (0.03 = 3%)")
    rate_from: datetime.date | None = None          # default: inizio maturazione / oggi


class MovementIn(BaseModel):
    amount: float                                    # positivo = versamento, negativo = prelievo
    date: datetime.date | None = None


class LockIn(BaseModel):
    amount: float = Field(gt=0)
    start_date: datetime.date
    end_date: datetime.date
    annual_rate: float = Field(ge=0, le=1)
    payout: Literal["MONTHLY", "ANNUAL", "AT_MATURITY"] = "AT_MATURITY"
    redeemable: bool = False
    early_rate: float = Field(0.0, ge=0, le=1)


class RedeemIn(BaseModel):
    date: datetime.date | None = None
