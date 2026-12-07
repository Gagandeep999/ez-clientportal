from collections.abc import Generator
from datetime import datetime, timezone

import httpx
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.models import ClientInvitation, ClientMembership, User

bearer_scheme = HTTPBearer(auto_error=False)
_jwks_client: PyJWKClient | None = None


def get_database() -> Generator[Session, None, None]:
    yield from get_db()


def _get_jwks_client() -> PyJWKClient:
    global _jwks_client
    if not settings.clerk_jwks_url or not settings.clerk_issuer:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication is not configured",
        )
    if _jwks_client is None:
        _jwks_client = PyJWKClient(settings.clerk_jwks_url)
    return _jwks_client


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_database),
) -> User:
    if credentials is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")

    try:
        signing_key = _get_jwks_client().get_signing_key_from_jwt(credentials.credentials).key
        decode_options = {"verify_aud": bool(settings.clerk_audience)}
        claims = jwt.decode(
            credentials.credentials,
            signing_key,
            algorithms=["RS256"],
            issuer=settings.clerk_issuer or None,
            audience=settings.clerk_audience if settings.clerk_audience else None,
            options=decode_options,
        )
    except (jwt.PyJWTError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired session") from exc

    subject = claims.get("sub")
    if not isinstance(subject, str) or not subject:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid session subject")

    user = db.query(User).filter(User.external_subject == subject, User.is_active.is_(True)).one_or_none()
    if user is None:
        user = _provision_from_accepted_invitation(subject, db)
    return user


def _provision_from_accepted_invitation(subject: str, db: Session) -> User:
    if not settings.clerk_secret_key:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is not provisioned")
    try:
        response = httpx.get(
            f"https://api.clerk.com/v1/users/{subject}",
            headers={"Authorization": f"Bearer {settings.clerk_secret_key}"},
            timeout=5,
        )
        response.raise_for_status()
        identity = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to verify invitation",
        ) from exc

    addresses = {
        item.get("email_address", "").strip().lower()
        for item in identity.get("email_addresses", [])
        if isinstance(item, dict) and isinstance(item.get("email_address"), str)
    }
    if not addresses:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is not provisioned")

    now = datetime.now(timezone.utc)
    invitation_records = (
        db.query(ClientInvitation)
        .filter(
            ClientInvitation.email.in_(addresses),
            ClientInvitation.expires_at > now,
        )
        .with_for_update()
        .all()
    )
    existing_user = (
        db.query(User)
        .filter(User.external_subject == subject, User.is_active.is_(True))
        .one_or_none()
    )
    if existing_user is not None:
        return existing_user

    invitations = [invitation for invitation in invitation_records if invitation.accepted_at is None]
    if not invitations:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is not provisioned")

    primary_address_id = identity.get("primary_email_address_id")
    email = next(
        (
            item["email_address"].strip().lower()
            for item in identity.get("email_addresses", [])
            if isinstance(item, dict) and item.get("id") == primary_address_id
        ),
        invitations[0].email,
    )
    user = User(external_subject=subject, email=email, role="client")
    db.add(user)
    db.flush()
    membership_roles: dict[int, str] = {}
    for invitation in invitations:
        if (
            invitation.client_id not in membership_roles
            or invitation.role == "workspace_admin"
        ):
            membership_roles[invitation.client_id] = invitation.role
        invitation.accepted_at = now
    for workspace_id, role in membership_roles.items():
        db.add(ClientMembership(user_id=user.id, workspace_id=workspace_id, role=role))
    db.commit()
    db.refresh(user)
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Administrator access required")
    return user


def require_client_membership(client_id: int, db: Session, user: User) -> None:
    if user.role == "admin":
        return
    membership = (
        db.query(ClientMembership.id)
        .filter(ClientMembership.user_id == user.id, ClientMembership.workspace_id == client_id)
        .first()
    )
    if membership is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not allowed to access this workspace")


def require_workspace_admin(client_id: int, db: Session, user: User) -> None:
    if user.role == "admin":
        return
    membership_role = (
        db.query(ClientMembership.role)
        .filter(
            ClientMembership.user_id == user.id,
            ClientMembership.workspace_id == client_id,
        )
        .scalar()
    )
    if membership_role != "workspace_admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Workspace administrator access required",
        )
