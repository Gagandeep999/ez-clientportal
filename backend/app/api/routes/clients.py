from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_database, require_admin, require_client_membership
from app.core.config import settings
from app.models import AuditLog, Category, CategoryTemplate, ClientMembership, ClientWorkspace, User
from app.models import ClientInvitation
from app.schemas import (
    ClientCreate,
    ClientInvitationCreate,
    ClientInvitationOut,
    ClientOut,
    UserOut,
)

router = APIRouter(tags=["clients"])


@router.get("/me", response_model=UserOut)
def read_me(current_user: User = Depends(get_current_user)) -> User:
    return current_user


@router.get("/clients", response_model=list[ClientOut])
def list_clients(
    db: Session = Depends(get_database),
    current_user: User = Depends(get_current_user),
) -> list[ClientWorkspace]:
    query = db.query(ClientWorkspace).filter(ClientWorkspace.status == "active")
    if current_user.role != "admin":
        query = query.join(ClientMembership).filter(ClientMembership.user_id == current_user.id)
    return query.order_by(ClientWorkspace.name.asc()).all()


@router.post("/clients", response_model=ClientOut, status_code=status.HTTP_201_CREATED)
def create_client(
    payload: ClientCreate,
    db: Session = Depends(get_database),
    current_user: User = Depends(require_admin),
) -> ClientWorkspace:
    client = ClientWorkspace(name=payload.name.strip())
    if not client.name:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Workspace name is required")
    db.add(client)
    db.flush()
    templates = db.query(CategoryTemplate).filter(CategoryTemplate.is_active.is_(True)).order_by(CategoryTemplate.name).all()
    for template in templates:
        db.add(Category(client_id=client.id, name=template.name))
    db.add(
        AuditLog(
            actor_user_id=current_user.id,
            client_id=client.id,
            action="workspace.created",
            entity_type="client_workspace",
            entity_id=str(client.id),
        )
    )
    db.commit()
    db.refresh(client)
    return client


@router.get("/clients/{client_id}", response_model=ClientOut)
def get_client(
    client_id: int,
    db: Session = Depends(get_database),
    current_user: User = Depends(get_current_user),
) -> ClientWorkspace:
    require_client_membership(client_id, db, current_user)
    client = db.query(ClientWorkspace).filter(ClientWorkspace.id == client_id).one_or_none()
    if client is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
    return client


@router.post(
    "/clients/{client_id}/invitations",
    response_model=ClientInvitationOut,
    status_code=status.HTTP_201_CREATED,
)
def invite_client_user(
    client_id: int,
    payload: ClientInvitationCreate,
    db: Session = Depends(get_database),
    current_user: User = Depends(require_admin),
) -> ClientInvitation:
    if not settings.clerk_secret_key:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Invitation service is not configured")
    client = db.query(ClientWorkspace).filter(ClientWorkspace.id == client_id).one_or_none()
    if client is None or client.status != "active":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Active workspace not found")
    email = payload.email.strip().lower()
    expires_at = datetime.now(timezone.utc) + timedelta(days=7)
    frontend_origin = settings.frontend_origin.rstrip("/")
    sign_in_url = f"{frontend_origin}/sign-in"
    redirect_path = "/"
    sign_in_url = f"{sign_in_url}?{urlencode({'redirect_url': redirect_path})}"
    try:
        response = httpx.post(
            "https://api.clerk.com/v1/invitations",
            headers={"Authorization": f"Bearer {settings.clerk_secret_key}"},
            json={
                "email_address": email,
                "redirect_url": sign_in_url,
                "notify": True,
                "expires_in_days": 7,
                "public_metadata": {"client_id": client_id},
            },
            timeout=10,
        )
        response.raise_for_status()
        external_id = response.json().get("id")
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Identity provider could not send the invitation",
        ) from exc
    if not isinstance(external_id, str) or not external_id:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Identity provider returned an invalid invitation")

    invitation = ClientInvitation(
        external_invitation_id=external_id,
        email=email,
        client_id=client_id,
        invited_by_user_id=current_user.id,
        expires_at=expires_at,
    )
    db.add(invitation)
    db.add(
        AuditLog(
            actor_user_id=current_user.id,
            client_id=client_id,
            action="client.invited",
            entity_type="client_invitation",
            entity_id=external_id,
        )
    )
    db.commit()
    db.refresh(invitation)
    return invitation


