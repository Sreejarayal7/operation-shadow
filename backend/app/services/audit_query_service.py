import uuid

from sqlalchemy import String, and_, cast, func, or_, select
from sqlalchemy.orm import Session

from app.models.audit_event import AuditEvent
from app.models.case_member import CaseMember
from app.models.user import User
from app.schemas.audit import AuditEventOut, ChainStatus
from app.services.audit_service import verify_chain


def _visible(user_id: uuid.UUID):
    owned = select(CaseMember.case_id).where(
        CaseMember.user_id == user_id, CaseMember.case_role == "owner"
    )
    owned_text = select(cast(CaseMember.case_id, String)).where(
        CaseMember.user_id == user_id, CaseMember.case_role == "owner"
    )
    return or_(
        AuditEvent.user_id == user_id,
        and_(AuditEvent.target_type == "case", AuditEvent.target_id.in_(owned)),
        AuditEvent.detail["case_id"].astext.in_(owned_text),
    )


def list_events(
    db: Session,
    user_id: uuid.UUID,
    action_prefix: str | None,
    limit: int,
    offset: int,
) -> tuple[list[AuditEventOut], int]:
    conditions = [_visible(user_id)]
    if action_prefix:
        conditions.append(AuditEvent.action.startswith(action_prefix, autoescape=True))

    total = db.scalar(select(func.count()).select_from(AuditEvent).where(*conditions)) or 0
    rows = db.execute(
        select(AuditEvent, User.email, User.full_name)
        .outerjoin(User, User.id == AuditEvent.user_id)
        .where(*conditions)
        .order_by(AuditEvent.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    items = [
        AuditEventOut(
            id=event.id,
            action=event.action,
            target_type=event.target_type,
            target_id=event.target_id,
            actor_email=email,
            actor_name=name,
            detail=event.detail,
            row_hash=event.row_hash,
            created_at=event.created_at,
        )
        for event, email, name in rows
    ]
    return items, total


def chain_status(db: Session) -> ChainStatus:
    ok, _ = verify_chain(db)
    checked = db.scalar(select(func.count()).select_from(AuditEvent)) or 0
    return ChainStatus(intact=ok, events_checked=checked)