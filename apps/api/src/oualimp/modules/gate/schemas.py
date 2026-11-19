from datetime import datetime

from pydantic import BaseModel

from oualimp.modules.concrete import WithdrawalStatus
from oualimp.money import Quantity
from oualimp.text import required_text


class ScanIn(BaseModel):
    number: required_text(1, 40)


class ExitOut(BaseModel):
    number: str
    order_number: str
    plant_code: str
    customer_name: str | None = None
    internal_recipient: str | None = None
    destination: str
    product_code: str
    quantity_m3: Quantity
    truck: str
    driver: str
    status: WithdrawalStatus
    exited_at: datetime | None = None
    exited_by_name: str | None = None
