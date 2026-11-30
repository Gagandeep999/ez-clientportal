from app.db.session import SessionLocal
from app.maintenance import purge_expired_import_drafts


def main() -> None:
    with SessionLocal() as db:
        removed = purge_expired_import_drafts(db)
    print(f"Removed {removed} expired import previews.")


if __name__ == "__main__":
    main()
