"""Every PayTrace table. Money is always an integer number of paise."""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

CAUSES = (
    "duplicate_payment",
    "missing_confirmation",
    "wrong_amount",
    "late_settlement",
    "partial_refund",
    "missing_order",
    "unknown",
)
CASE_STATUSES = (
    "open",
    "investigating",
    "awaiting_approval",
    "needs_manual_review",
    "resolved",
    "rejected",
)


def one_of(column: str, values: tuple[str, ...]) -> str:
    """Build a rule such as: status IN ('open', 'resolved')."""
    choices = ", ".join(f"'{value}'" for value in values)
    return f"{column} IN ({choices})"


class Base(DeclarativeBase):
    type_annotation_map = {
        str: Text,
        int: BigInteger,
        datetime: DateTime(timezone=True),
        dict[str, Any]: JSONB,
        list[str]: JSONB,
    }


# ---------- Business records: the only tables the agent can read ----------


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint("amount_paise > 0", name="orders_amount_positive"),
        CheckConstraint(
            "refunded_paise BETWEEN 0 AND amount_paise", name="orders_refund_valid"
        ),
        CheckConstraint(
            one_of("status", ("pending", "paid", "refunded", "cancelled")),
            name="orders_status_valid",
        ),
    )

    id: Mapped[str] = mapped_column(primary_key=True)
    customer_id: Mapped[str] = mapped_column(index=True)
    amount_paise: Mapped[int]
    refunded_paise: Mapped[int] = mapped_column(server_default="0")
    status: Mapped[str]
    customer_note: Mapped[str | None]
    created_at: Mapped[datetime]


class GatewayTransaction(Base):
    __tablename__ = "gateway_transactions"
    __table_args__ = (
        CheckConstraint("amount_paise > 0", name="gateway_amount_positive"),
        CheckConstraint(
            one_of("kind", ("payment", "refund")), name="gateway_kind_valid"
        ),
        CheckConstraint(
            one_of("status", ("pending", "captured", "failed")),
            name="gateway_status_valid",
        ),
    )

    id: Mapped[str] = mapped_column(primary_key=True)
    # Not a foreign key: a "missing order" payment points to no real order.
    order_ref: Mapped[str] = mapped_column(index=True)
    customer_id: Mapped[str] = mapped_column(index=True)
    kind: Mapped[str]
    amount_paise: Mapped[int]
    status: Mapped[str]
    created_at: Mapped[datetime]


class BankSettlement(Base):
    __tablename__ = "bank_settlements"

    id: Mapped[str] = mapped_column(primary_key=True)
    # Not a foreign key: real bank files can contain unknown references.
    gateway_ref: Mapped[str] = mapped_column(index=True)
    # Negative when the bank takes money back for a refund.
    amount_paise: Mapped[int]
    settled_at: Mapped[datetime]


# ---------- Workflow: cases, investigations, approvals ----------


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    email: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Case(Base):
    __tablename__ = "cases"
    __table_args__ = (
        CheckConstraint(one_of("case_type", CAUSES), name="cases_type_valid"),
        CheckConstraint(one_of("status", CASE_STATUSES), name="cases_status_valid"),
        CheckConstraint("amount_at_risk_paise >= 0", name="cases_risk_not_negative"),
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    # Unique: running the matching engine twice cannot open the same case twice.
    order_ref: Mapped[str] = mapped_column(unique=True)
    gateway_ref: Mapped[str | None]
    case_type: Mapped[str] = mapped_column(server_default="unknown")
    status: Mapped[str] = mapped_column(server_default="open", index=True)
    amount_at_risk_paise: Mapped[int]
    is_demo: Mapped[bool] = mapped_column(server_default="false")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class AgentRun(Base):
    __tablename__ = "agent_runs"
    __table_args__ = (
        CheckConstraint(
            one_of("status", ("running", "completed", "failed")),
            name="agent_runs_status_valid",
        ),
        # A case can have many runs, but only one at a time.
        Index(
            "agent_runs_one_active",
            "case_id",
            unique=True,
            postgresql_where=text("status = 'running'"),
        ),
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id"), index=True)
    status: Mapped[str] = mapped_column(server_default="running")
    model: Mapped[str]
    # How many times this run was started or resumed after a crash.
    attempts: Mapped[int] = mapped_column(server_default="0")
    llm_calls: Mapped[int] = mapped_column(server_default="0")
    tokens: Mapped[int] = mapped_column(server_default="0")
    # One US dollar is 1,000,000 micro-dollars, so no floats are needed.
    cost_micro_usd: Mapped[int] = mapped_column(server_default="0")
    error: Mapped[str | None]
    started_at: Mapped[datetime] = mapped_column(server_default=func.now())
    finished_at: Mapped[datetime | None]


class AgentStep(Base):
    __tablename__ = "agent_steps"
    # A step saved again after a crash cannot be stored twice.
    __table_args__ = (
        UniqueConstraint("run_id", "step_number", name="agent_steps_once"),
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("agent_runs.id"))
    step_number: Mapped[int]
    name: Mapped[str]
    input: Mapped[dict[str, Any]]
    output: Mapped[dict[str, Any]]
    duration_ms: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Proposal(Base):
    __tablename__ = "proposals"
    __table_args__ = (
        CheckConstraint(
            one_of("source", ("rules", "agent")), name="proposals_source_valid"
        ),
        CheckConstraint(one_of("cause", CAUSES), name="proposals_cause_valid"),
        CheckConstraint(
            one_of("decision", ("pending", "approved", "rejected")),
            name="proposals_decision_valid",
        ),
        CheckConstraint("amount_paise >= 0", name="proposals_amount_not_negative"),
        # The database itself refuses a decision that has no human behind it.
        CheckConstraint(
            "decision = 'pending' OR decided_by IS NOT NULL",
            name="proposals_decision_has_human",
        ),
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id"), index=True)
    # Unique: one run can save only one proposal, even if it is resumed.
    run_id: Mapped[int | None] = mapped_column(ForeignKey("agent_runs.id"), unique=True)
    source: Mapped[str]
    cause: Mapped[str]
    evidence_ids: Mapped[list[str]]
    action: Mapped[str]
    target_id: Mapped[str | None]
    amount_paise: Mapped[int]
    needs_review: Mapped[bool]
    explanation: Mapped[str]
    decision: Mapped[str] = mapped_column(server_default="pending")
    decided_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Correction(Base):
    __tablename__ = "corrections"
    __table_args__ = (
        CheckConstraint("amount_paise >= 0", name="corrections_amount_not_negative"),
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    proposal_id: Mapped[int] = mapped_column(ForeignKey("proposals.id"))
    action: Mapped[str]
    target_id: Mapped[str]
    amount_paise: Mapped[int]
    # Example: "refund_payment:pay_8f3k". Unique, so it cannot run twice.
    idempotency_key: Mapped[str] = mapped_column(unique=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    actor: Mapped[str]
    event: Mapped[str]
    case_id: Mapped[int | None] = mapped_column(ForeignKey("cases.id"), index=True)
    details: Mapped[dict[str, Any]]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


# ---------- Evaluation: a separate schema the agent cannot open ----------


class EvalAnswer(Base):
    __tablename__ = "answers"
    __table_args__ = (
        CheckConstraint(one_of("cause", CAUSES), name="answers_cause_valid"),
        CheckConstraint(one_of("split", ("dev", "test")), name="answers_split_valid"),
        {"schema": "eval"},
    )

    order_ref: Mapped[str] = mapped_column(primary_key=True)
    # The type of error that was planted, and how hard it is to solve.
    planted_type: Mapped[str]
    difficulty: Mapped[str]
    # The correct answer. It is "unknown" when the evidence is too weak.
    cause: Mapped[str]
    action: Mapped[str]
    split: Mapped[str]


class EvalRun(Base):
    __tablename__ = "runs"
    __table_args__ = (
        CheckConstraint(
            one_of("method", ("rules", "single_prompt", "agent")),
            name="runs_method_valid",
        ),
        CheckConstraint(one_of("split", ("dev", "test")), name="runs_split_valid"),
        {"schema": "eval"},
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    method: Mapped[str]
    split: Mapped[str]
    model: Mapped[str]
    # True when the fake model was used, so the numbers are not real results.
    is_mock: Mapped[bool]
    case_count: Mapped[int]
    correct_count: Mapped[int]
    cost_micro_usd: Mapped[int]
    duration_ms: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class EvalResult(Base):
    __tablename__ = "results"
    __table_args__ = {"schema": "eval"}

    run_id: Mapped[int] = mapped_column(ForeignKey("eval.runs.id"), primary_key=True)
    order_ref: Mapped[str] = mapped_column(
        ForeignKey("eval.answers.order_ref"), primary_key=True
    )
    predicted_cause: Mapped[str]
    predicted_action: Mapped[str]
    is_correct: Mapped[bool]
    cost_micro_usd: Mapped[int]
    duration_ms: Mapped[int]
