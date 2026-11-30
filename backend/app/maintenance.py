from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models import ImportDraft


def purge_expired_import_drafts(db: Session) -> int:
    now = datetime.now(timezone.utc)
    expired_drafts = db.query(ImportDraft).filter(ImportDraft.expires_at <= now).all()
    for draft in expired_drafts:
        db.delete(draft)
    if expired_drafts:
        db.commit()
    return len(expired_drafts)
