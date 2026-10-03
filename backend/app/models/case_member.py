import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class CaseMember(Base):
    __tablename__ = "case_members"
    __table_args__ = (
        CheckConstraint("case_role IN ('owner', 'analyst', 'viewer')", name="ck_case_members_role"),
    )

    # The pair (case_id, user_id) is the primary key, so a user can only be
    # a member of the same case once.
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cases.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )
    case_role: Mapped[str] = mapped_column(String(20), default="analyst", server_default="analyst")
    added_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )