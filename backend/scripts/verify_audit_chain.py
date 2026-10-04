from app.db.session import SessionLocal
from app.services.audit_service import verify_chain

with SessionLocal() as db:
    ok, bad_id = verify_chain(db)

print("audit chain intact" if ok else f"audit chain BROKEN at event id {bad_id}")