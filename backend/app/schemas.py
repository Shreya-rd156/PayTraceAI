"""The exact shape of every API request and response."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, field_validator


class FromDatabase(BaseModel):
    """Lets Pydantic read values straight from a database object."""

    model_config = ConfigDict(from_attributes=True)


class LoginRequest(BaseModel):
    email: str
    password: str


class SessionOut(BaseModel):
    email: str | None


class CaseOut(FromDatabase):
    id: int
    order_ref: str
    gateway_ref: str | None
    case_type: str
    status: str
    amount_at_risk_paise: int
    is_demo: bool
    created_at: datetime


class CaseList(BaseModel):
    cases: list[CaseOut]
    total: int
    page: int
    page_size: int


class TypeCount(BaseModel):
    case_type: str
    count: int


class DashboardOut(BaseModel):
    money_at_risk_paise: int
    open_cases: int
    awaiting_approval: int
    not_sure: int
    by_type: list[TypeCount]
    recent: list[CaseOut]


class OrderOut(FromDatabase):
    id: str
    amount_paise: int
    refunded_paise: int
    status: str
    customer_note: str | None
    created_at: datetime


class TransactionOut(FromDatabase):
    id: str
    kind: str
    amount_paise: int
    status: str
    created_at: datetime


class SettlementOut(FromDatabase):
    id: str
    gateway_ref: str
    amount_paise: int
    settled_at: datetime


class ProposalOut(FromDatabase):
    id: int
    source: str
    cause: str
    evidence_ids: list[str]
    action: str
    target_id: str | None
    amount_paise: int
    needs_review: bool
    explanation: str
    decision: str


class StepOut(FromDatabase):
    step_number: int
    name: str
    input: dict[str, Any]
    output: dict[str, Any]
    duration_ms: int


class RunOut(FromDatabase):
    id: int
    status: str
    model: str
    attempts: int
    llm_calls: int
    tokens: int
    cost_micro_usd: int
    error: str | None


class AuditOut(FromDatabase):
    id: int
    actor: str
    event: str
    created_at: datetime

    @field_validator("actor")
    @classmethod
    def hide_email(cls, actor: str) -> str:
        """Anyone can read a case, so never show a reviewer's email address."""
        return "reviewer" if "@" in actor else actor


class CaseDetail(BaseModel):
    case: CaseOut
    order: OrderOut | None
    transactions: list[TransactionOut]
    settlements: list[SettlementOut]
    proposal: ProposalOut | None
    run: RunOut | None
    steps: list[StepOut]
    audit: list[AuditOut]


class CaseCreated(BaseModel):
    case_id: int


class EvaluationOut(FromDatabase):
    method: str
    split: str
    model: str
    case_count: int
    correct_count: int
    cost_micro_usd: int
    duration_ms: int
    created_at: datetime
