import datetime
from typing import Literal

from pydantic import BaseModel, Field

Compartment = Literal["REDDITO", "CRESCITA", "MONETARIO_PLUS", "SICUREZZA", "TFR_SILENTE"]


class PensionEntryIn(BaseModel):
    account_id: int
    compartment: Compartment
    date: datetime.date
    kind: Literal["CONTRIBUTION", "WITHDRAWAL", "SWITCH_IN", "SWITCH_OUT", "FEE", "MORA"] = "CONTRIBUTION"
    source: Literal["EMPLOYEE", "EMPLOYER", "TFR", "VOLUNTARY"] | None = None
    quotas: float = Field(gt=0)
    amount: float = Field(gt=0, description="Importo in EUR")
    notes: str | None = None


class PensionQuoteIn(BaseModel):
    compartment: Compartment
    month: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    value: float = Field(gt=0)
