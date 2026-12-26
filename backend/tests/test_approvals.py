"""Only a logged-in person can approve, and each action does what it says."""

import pytest
from sqlalchemy import select

from app.config import settings
from app.models import AuditLog, Order
from tests.helpers import (
    REVIEWER_EMAIL,
    add_broken_order,
    investigate,
    latest_proposal,
    refunds_for,
)


def approve(client, session, case) -> int:
    proposal = latest_proposal(session, case.id)
    status = client.post(f"/api/proposals/{proposal.id}/approve").status_code
    session.expire_all()
    return status


@pytest.mark.parametrize("path", ["proposals/1/approve", "proposals/1/reject"])
def test_visitors_cannot_decide(client, session, path):
    case = add_broken_order(session, "duplicate_payment", "clear")
    assert client.post(f"/api/{path}").status_code == 401
    client.cookies.set("paytrace_session", "forged-value")
    assert client.post(f"/api/{path}").status_code == 401
    session.expire_all()
    assert case.status == "awaiting_approval"


def test_visitors_cannot_start_investigations(client, session):
    case = add_broken_order(session, "duplicate_payment", "tricky")
    assert client.post(f"/api/cases/{case.id}/investigate").status_code == 401


def test_approving_a_duplicate_creates_one_refund(reviewer_client, session):
    case = add_broken_order(session, "duplicate_payment", "clear")
    order = session.get_one(Order, case.order_ref)
    assert approve(reviewer_client, session, case) == 204
    refunds = refunds_for(session, case.order_ref)
    assert [refund.amount_paise for refund in refunds] == [order.amount_paise]
    assert case.status == "resolved"


def test_approving_a_wrong_amount_refunds_only_the_difference(reviewer_client, session):
    case = add_broken_order(session, "wrong_amount", "clear")
    assert approve(reviewer_client, session, case) == 204
    refund = refunds_for(session, case.order_ref)[0]
    assert refund.amount_paise == case.amount_at_risk_paise


def test_approving_a_missing_confirmation_marks_it_paid(reviewer_client, session):
    case = add_broken_order(session, "missing_confirmation", "clear")
    assert approve(reviewer_client, session, case) == 204
    assert session.get_one(Order, case.order_ref).status == "paid"


def test_approving_a_partial_refund_records_it(reviewer_client, session):
    case = add_broken_order(session, "partial_refund", "clear")
    assert approve(reviewer_client, session, case) == 204
    order = session.get_one(Order, case.order_ref)
    assert order.refunded_paise == case.amount_at_risk_paise


def test_approving_a_missing_order_creates_it(reviewer_client, session):
    case = add_broken_order(session, "missing_order", "clear")
    assert session.get(Order, case.order_ref) is None
    assert approve(reviewer_client, session, case) == 204
    order = session.get_one(Order, case.order_ref)
    assert order.amount_paise == case.amount_at_risk_paise


def test_approving_a_late_settlement_changes_no_records(reviewer_client, session):
    case = add_broken_order(session, "late_settlement", "clear")
    assert approve(reviewer_client, session, case) == 204
    assert refunds_for(session, case.order_ref) == []
    assert case.status == "resolved"


def test_rejecting_changes_no_records(reviewer_client, session):
    case = add_broken_order(session, "duplicate_payment", "clear")
    proposal = latest_proposal(session, case.id)
    path = f"/api/proposals/{proposal.id}"
    assert reviewer_client.post(f"{path}/reject").status_code == 204
    assert reviewer_client.post(f"{path}/approve").status_code == 409
    session.expire_all()
    assert refunds_for(session, case.order_ref) == []
    assert case.status == "rejected"


def test_not_sure_cannot_be_approved(reviewer_client, session):
    case = add_broken_order(session, "duplicate_payment", "ambiguous")
    investigate(session, case)
    assert approve(reviewer_client, session, case) == 409


def test_audit_log_names_the_reviewer(reviewer_client, session):
    case = add_broken_order(session, "duplicate_payment", "clear")
    approve(reviewer_client, session, case)
    rows = session.scalars(select(AuditLog).order_by(AuditLog.id)).all()
    assert [(row.actor, row.event) for row in rows] == [
        ("rules", "case_opened"),
        (REVIEWER_EMAIL, "proposal_approved"),
        ("system", "correction_applied"),
    ]


def test_case_page_hides_the_reviewer_email(reviewer_client, session):
    case = add_broken_order(session, "duplicate_payment", "clear")
    approve(reviewer_client, session, case)
    response = reviewer_client.get(f"/api/cases/{case.id}")
    assert REVIEWER_EMAIL not in response.text
    actors = [row["actor"] for row in response.json()["audit"]]
    assert actors == ["rules", "reviewer", "system"]


def test_too_many_wrong_passwords_are_blocked(client):
    wrong = {"email": REVIEWER_EMAIL, "password": "wrong"}
    codes = [client.post("/api/auth/login", json=wrong).status_code for _ in range(6)]
    assert codes == [401] * 5 + [429]


def test_logout_ends_the_session(reviewer_client):
    assert reviewer_client.get("/api/auth/me").json()["email"] == REVIEWER_EMAIL
    reviewer_client.post("/api/auth/logout")
    assert reviewer_client.get("/api/auth/me").json()["email"] is None


def test_demo_works_without_login_and_is_limited(client, monkeypatch):
    monkeypatch.setattr(settings, "demo_max_per_hour", 1)
    response = client.post("/api/demo")
    assert response.status_code == 202
    detail = client.get(f"/api/cases/{response.json()['case_id']}").json()
    assert detail["case"]["status"] == "awaiting_approval"
    assert detail["proposal"]["cause"] == "duplicate_payment"
    assert client.post("/api/demo").status_code == 429


def test_dashboard_and_case_list(client, session):
    first = add_broken_order(session, "duplicate_payment", "clear")
    add_broken_order(session, "late_settlement", "tricky")

    dashboard = client.get("/api/dashboard").json()
    assert dashboard["open_cases"] == 2
    assert dashboard["awaiting_approval"] == 1

    found = client.get("/api/cases", params={"search": first.order_ref}).json()
    assert [case["id"] for case in found["cases"]] == [first.id]
    waiting = client.get("/api/cases", params={"status": "open"}).json()
    assert waiting["total"] == 1
    assert client.get("/api/cases", params={"status": "wrong"}).status_code == 422
    assert client.get("/api/cases", params={"search": "%"}).json()["total"] == 0
    assert client.get("/api/cases/999").status_code == 404
