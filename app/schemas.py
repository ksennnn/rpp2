from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ContractCreate(BaseModel):
    number: str = Field(min_length=2, max_length=40)
    title: str = Field(min_length=2, max_length=250)
    counterparty_name: str
    contract_type: str
    amount: Decimal = Field(gt=0)
    currency: str = "RUB"
    effective_date: datetime | None = None
    response_deadline: datetime | None = None
    document_url: str | None = None

class ActionBody(BaseModel):
    comment: str | None = None
    legal_ok: bool | None = None
    finance_ok: bool | None = None
    counterparty_ok: bool | None = None
    legal_comment: str | None = None
    finance_comment: str | None = None
    revision_comment: str | None = None

class ContractOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    number: str
    status: str
    title: str
    counterparty_name: str
    contract_type: str
    amount: Decimal
    currency: str
    effective_date: datetime | None
    response_deadline: datetime | None
    document_url: str | None
    legal_ok: bool | None
    finance_ok: bool | None
    counterparty_ok: bool | None
    created_at: datetime
    updated_at: datetime

class HistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    action: str
    from_status: str | None
    to_status: str
    actor_role: str
    actor: str
    comment: str | None
    occurred_at: datetime
