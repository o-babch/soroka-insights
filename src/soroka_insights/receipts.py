from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field

_DECIMAL = "Plain decimal with a dot, no currency sign, e.g. 1.90."


class LineItem(BaseModel):
    description: str
    quantity: Decimal = Field(description=f"Units; 1 when the receipt shows none. {_DECIMAL}")
    total: Decimal = Field(description=f"Line total as printed, after discounts. {_DECIMAL}")


class Receipt(BaseModel):
    merchant: str
    purchased_on: date | None = Field(description="Purchase date; null when not printed.")
    currency: str = Field(pattern=r"^[A-Z]{3}$", description="ISO 4217 code, e.g. EUR.")
    items: list[LineItem]
    total: Decimal = Field(description=f"Grand total the customer paid. {_DECIMAL}")
