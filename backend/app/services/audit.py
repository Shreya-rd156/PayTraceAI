"""Writes the audit log. The backend login can add rows but never edit them."""

from typing import Any

from sqlalchemy.orm import Session

from app.models import AuditLog


def write_audit(
    session: Session, actor: str, event: str, case_id: int, **details: Any
) -> None:
    """Add one row. It is saved together with the change it describes."""
    session.add(AuditLog(actor=actor, event=event, case_id=case_id, details=details))
