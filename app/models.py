import enum
import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


class Status(str, enum.Enum):
    DRAFT = "draft"
    SUBMITTED = "submitted"
    LEGAL_REVIEW = "legal_review"
    FINANCE_REVIEW = "finance_review"
    PARALLEL_REVIEW = "parallel_review"
    COUNTERPARTY_REVIEW = "counterparty_review"
    REVISION = "revision"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"
    CANCELLED = "cancelled"

STATUSES = [s.value for s in Status]

def now():
    return datetime.now(UTC)

class Contract(Base):
    __tablename__ = "contracts"
    __table_args__ = (
        CheckConstraint(
            "status IN (" + ",".join("'" + s + "'" for s in STATUSES) + ")",
            name="ck_contract_status",
        ),
        Index("ix_contracts_status", "status"),
    )
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    number: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default=Status.DRAFT.value)
    title: Mapped[str] = mapped_column(String(250), nullable=False)
    counterparty_name: Mapped[str] = mapped_column(String(200), nullable=False)
    contract_type: Mapped[str] = mapped_column(String(80), nullable=False)
    amount: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="RUB")
    effective_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    response_deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    document_url: Mapped[str | None] = mapped_column(String(500))
    legal_ok: Mapped[bool | None] = mapped_column(Boolean)
    finance_ok: Mapped[bool | None] = mapped_column(Boolean)
    legal_comment: Mapped[str | None] = mapped_column(Text)
    finance_comment: Mapped[str | None] = mapped_column(Text)
    counterparty_ok: Mapped[bool | None] = mapped_column(Boolean)
    revision_comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now, nullable=False)
    history: Mapped[list["ContractHistory"]] = relationship(back_populates="contract", order_by="ContractHistory.occurred_at")

class ContractHistory(Base):
    __tablename__ = "contract_history"
    __table_args__ = (Index("ix_contract_history_contract_id", "contract_id"),)
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    contract_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("contracts.id"), nullable=False)
    action: Mapped[str] = mapped_column(String(50), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(30))
    to_status: Mapped[str] = mapped_column(String(30), nullable=False)
    actor_role: Mapped[str] = mapped_column(String(40), nullable=False)
    actor: Mapped[str] = mapped_column(String(120), nullable=False)
    comment: Mapped[str | None] = mapped_column(Text)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, nullable=False)
    contract: Mapped[Contract] = relationship(back_populates="history")
