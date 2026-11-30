import os

from app.db.session import SessionLocal
from app.models import User


def main() -> None:
    external_subject = os.environ.get("CLERK_ADMIN_USER_ID", "").strip()
    email = os.environ.get("ADMIN_EMAIL", "").strip().lower()
    if not external_subject or not email:
        raise SystemExit("Set CLERK_ADMIN_USER_ID and ADMIN_EMAIL before bootstrapping the administrator.")

    with SessionLocal() as db:
        user = db.query(User).filter(User.external_subject == external_subject).one_or_none()
        if user is None:
            user = User(external_subject=external_subject, email=email, role="admin")
            db.add(user)
        else:
            user.email = email
            user.role = "admin"
            user.is_active = True
        db.commit()
        print(f"Administrator provisioned for {email}.")


if __name__ == "__main__":
    main()
