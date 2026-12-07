from datetime import datetime, timedelta, timezone
import logging

import httpx
from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import (
    get_current_user,
    get_database,
    require_admin,
    require_client_membership,
    require_workspace_admin,
)
from app.core.config import settings
from app.models import (
    AuditLog,
    Category,
    CategoryTemplate,
    ClientInvitation,
    ClientMembership,
    ClientWorkspace,
    ClassificationEvent,
    ImportBatch,
    ImportDraft,
    ImportDraftRow,
    ParserProfile,
    Transaction,
    TransactionNote,
    User,
    new_workspace_code,
)
from app.schemas import (
    ClientCreate,
    ClientInvitationCreate,
    ClientOut,
    UserOut,
    WorkspaceAccessOut,
    WorkspaceInvitationResult,
    WorkspaceMemberOut,
    WorkspaceMemberRoleUpdate,
)

router = APIRouter(tags=["clients"])
logger = logging.getLogger(__name__)


@router.get("/me", response_model=UserOut)
def read_me(current_user: User = Depends(get_current_user)) -> User:
    return current_user


@router.get("/clients", response_model=list[ClientOut])
def list_clients(
    db: Session = Depends(get_database),
    current_user: User = Depends(get_current_user),
) -> list[ClientOut]:
    query = db.query(ClientWorkspace).filter(ClientWorkspace.status == "active")
    if current_user.role == "admin":
        workspaces = query.order_by(ClientWorkspace.name.asc()).all()
        return [
            ClientOut.model_validate(workspace).model_copy(update={"workspace_role": "global_admin"})
            for workspace in workspaces
        ]

    memberships = (
        db.query(ClientWorkspace, ClientMembership.role)
        .join(ClientMembership, ClientMembership.workspace_id == ClientWorkspace.id)
        .filter(ClientWorkspace.status == "active", ClientMembership.user_id == current_user.id)
        .order_by(ClientWorkspace.name.asc())
        .all()
    )
    return [
        ClientOut.model_validate(workspace).model_copy(update={"workspace_role": role})
        for workspace, role in memberships
    ]


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _lookup_verified_clerk_user(email: str) -> tuple[str, str] | None:
    try:
        response = httpx.get(
            "https://api.clerk.com/v1/users",
            headers={"Authorization": f"Bearer {settings.clerk_secret_key}"},
            params={"email_address[]": email},
            timeout=10,
        )
        response.raise_for_status()
        identities = response.json()
    except httpx.HTTPStatusError as exc:
        logger.warning("Clerk user lookup failed: status=%s", exc.response.status_code)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not verify the existing Clerk account",
        ) from exc
    except httpx.RequestError as exc:
        logger.warning("Could not reach Clerk to find an existing user: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not verify the existing Clerk account",
        ) from exc
    except ValueError as exc:
        logger.warning("Clerk returned an invalid user lookup response")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Clerk returned an invalid user lookup response",
        ) from exc

    if not isinstance(identities, list):
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Clerk returned an invalid user lookup response",
        )
    for identity in identities:
        if not isinstance(identity, dict):
            continue
        subject = identity.get("id")
        addresses = identity.get("email_addresses")
        if not isinstance(subject, str) or not isinstance(addresses, list):
            continue
        for address in addresses:
            if not isinstance(address, dict):
                continue
            address_email = address.get("email_address")
            verification = address.get("verification")
            if (
                isinstance(address_email, str)
                and address_email.strip().casefold() == email.casefold()
                and isinstance(verification, dict)
                and verification.get("status") == "verified"
            ):
                return subject, address_email.strip().lower()
    return None


def _add_existing_clerk_user_to_workspace(
    *,
    client_id: int,
    email: str,
    role: str,
    current_user: User,
    db: Session,
) -> WorkspaceInvitationResult | None:
    identity = _lookup_verified_clerk_user(email)
    if identity is None:
        return None
    subject, verified_email = identity
    member = db.query(User).filter(User.external_subject == subject).one_or_none()
    email_owner = (
        db.query(User)
        .filter(func.lower(User.email) == verified_email)
        .one_or_none()
    )
    if email_owner is not None and email_owner.external_subject != subject:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This email is linked to a different ClientPortal account; resolve that account before adding access.",
        )
    if member is None:
        member = User(external_subject=subject, email=verified_email, role="client")
        db.add(member)
        db.flush()
    elif not member.is_active:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This ClientPortal account is inactive and cannot be added to a workspace.",
        )
    if member.role == "admin":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This account is already a global administrator.",
        )
    existing_membership = (
        db.query(ClientMembership)
        .filter(ClientMembership.workspace_id == client_id, ClientMembership.user_id == member.id)
        .one_or_none()
    )
    if existing_membership is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This account already has access to the workspace. Manage its role in Workspace members.",
        )

    membership = ClientMembership(user_id=member.id, workspace_id=client_id, role=role)
    db.add(membership)
    db.flush()
    db.add(
        AuditLog(
            actor_user_id=current_user.id,
            client_id=client_id,
            action="workspace.member_added_existing_account",
            entity_type="client_membership",
            entity_id=str(membership.id),
        )
    )
    db.commit()
    return WorkspaceInvitationResult(
        status="existing_account_added",
        email=verified_email,
        client_id=client_id,
        role=role,
        expires_at=None,
    )


@router.get("/admin/workspace-access", response_model=list[WorkspaceAccessOut])
def list_workspace_access(
    db: Session = Depends(get_database),
    current_user: User = Depends(require_admin),
) -> list[WorkspaceAccessOut]:
    now = datetime.now(timezone.utc)
    membership_rows = (
        db.query(ClientMembership, User, ClientWorkspace)
        .join(User, ClientMembership.user_id == User.id)
        .join(ClientWorkspace, ClientMembership.workspace_id == ClientWorkspace.id)
        .order_by(ClientWorkspace.name.asc(), User.email.asc())
        .all()
    )
    invitation_rows = (
        db.query(ClientInvitation, ClientWorkspace)
        .join(ClientWorkspace, ClientInvitation.client_id == ClientWorkspace.id)
        .order_by(ClientInvitation.created_at.desc())
        .all()
    )

    invitations_by_access: dict[tuple[int, str], list[ClientInvitation]] = {}
    workspace_by_id: dict[int, ClientWorkspace] = {}
    for invitation, workspace in invitation_rows:
        key = (invitation.client_id, invitation.email.strip().casefold())
        invitations_by_access.setdefault(key, []).append(invitation)
        workspace_by_id[workspace.id] = workspace

    result: list[WorkspaceAccessOut] = []
    membership_keys: set[tuple[int, str]] = set()
    for membership, user, workspace in membership_rows:
        key = (workspace.id, user.email.strip().casefold())
        membership_keys.add(key)
        invitations = invitations_by_access.get(key, [])
        latest_invitation = max(invitations, key=lambda item: item.created_at, default=None)
        accepted_at = max(
            (item.accepted_at for item in invitations if item.accepted_at is not None),
            default=None,
        )
        result.append(
            WorkspaceAccessOut(
                client_id=workspace.id,
                workspace_name=workspace.name,
                email=user.email,
                user_id=user.id,
                status="active" if user.is_active else "inactive",
                role="global_admin" if user.role == "admin" else membership.role,
                invited_at=latest_invitation.created_at if latest_invitation else None,
                accepted_at=accepted_at,
                expires_at=latest_invitation.expires_at if latest_invitation else None,
                access_since=membership.created_at,
            )
        )

    for key, invitations in invitations_by_access.items():
        if key in membership_keys:
            continue
        latest_invitation = max(invitations, key=lambda item: item.created_at)
        if any(item.accepted_at is not None for item in invitations):
            invitation_status = "accepted_without_access"
        elif any(_as_utc(item.expires_at) > now for item in invitations):
            invitation_status = "pending"
        else:
            invitation_status = "expired"
        workspace = workspace_by_id[key[0]]
        result.append(
            WorkspaceAccessOut(
                client_id=workspace.id,
                workspace_name=workspace.name,
                email=latest_invitation.email,
                user_id=None,
                status=invitation_status,
                role=latest_invitation.role,
                invited_at=latest_invitation.created_at,
                accepted_at=max(
                    (item.accepted_at for item in invitations if item.accepted_at is not None),
                    default=None,
                ),
                expires_at=latest_invitation.expires_at,
                access_since=None,
            )
        )

    return sorted(result, key=lambda item: (item.workspace_name.casefold(), item.email.casefold()))


@router.post("/clients", response_model=ClientOut, status_code=status.HTTP_201_CREATED)
def create_client(
    payload: ClientCreate,
    db: Session = Depends(get_database),
    current_user: User = Depends(require_admin),
) -> ClientWorkspace:
    client_name = payload.name.strip()
    if not client_name:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Workspace name is required")

    client = None
    for _ in range(32):
        workspace_code = new_workspace_code()
        try:
            with db.begin_nested():
                client = ClientWorkspace(name=client_name, workspace_code=workspace_code)
                db.add(client)
                db.flush()
            break
        except IntegrityError:
            code_exists = (
                db.query(ClientWorkspace.id)
                .filter(ClientWorkspace.workspace_code == workspace_code)
                .first()
            )
            if code_exists is None:
                raise
    if client is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not allocate a unique workspace code; try again",
        )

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


@router.delete("/clients/{client_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_client(
    client_id: int,
    db: Session = Depends(get_database),
    current_user: User = Depends(require_admin),
) -> Response:
    client = db.query(ClientWorkspace).filter(ClientWorkspace.id == client_id).one_or_none()
    if client is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")

    transaction_ids = db.query(Transaction.id).filter(Transaction.client_id == client_id)
    draft_ids = db.query(ImportDraft.id).filter(ImportDraft.client_id == client_id)

    db.query(ImportDraftRow).filter(
        ImportDraftRow.duplicate_transaction_id.in_(transaction_ids)
    ).update({ImportDraftRow.duplicate_transaction_id: None}, synchronize_session=False)
    db.query(ImportDraftRow).filter(ImportDraftRow.draft_id.in_(draft_ids)).delete(synchronize_session=False)
    db.query(TransactionNote).filter(TransactionNote.transaction_id.in_(transaction_ids)).delete(
        synchronize_session=False
    )
    db.query(ClassificationEvent).filter(ClassificationEvent.client_id == client_id).delete(
        synchronize_session=False
    )
    db.query(Transaction).filter(Transaction.client_id == client_id).delete(synchronize_session=False)
    db.query(ImportDraft).filter(ImportDraft.client_id == client_id).delete(synchronize_session=False)
    db.query(ImportBatch).filter(ImportBatch.client_id == client_id).delete(synchronize_session=False)
    db.query(ParserProfile).filter(ParserProfile.client_id == client_id).delete(synchronize_session=False)
    db.query(Category).filter(Category.client_id == client_id).delete(synchronize_session=False)
    db.query(ClientMembership).filter(ClientMembership.workspace_id == client_id).delete(synchronize_session=False)
    db.query(ClientInvitation).filter(ClientInvitation.client_id == client_id).delete(synchronize_session=False)
    db.query(AuditLog).filter(AuditLog.client_id == client_id).update(
        {AuditLog.client_id: None}, synchronize_session=False
    )
    db.delete(client)
    db.add(
        AuditLog(
            actor_user_id=current_user.id,
            action="workspace.deleted",
            entity_type="client_workspace",
            entity_id=str(client_id),
        )
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/clients/{client_id}/members", response_model=list[WorkspaceMemberOut])
def list_workspace_members(
    client_id: int,
    db: Session = Depends(get_database),
    current_user: User = Depends(get_current_user),
) -> list[WorkspaceMemberOut]:
    require_workspace_admin(client_id, db, current_user)
    rows = (
        db.query(ClientMembership, User)
        .join(User, ClientMembership.user_id == User.id)
        .filter(ClientMembership.workspace_id == client_id)
        .order_by(User.email.asc())
        .all()
    )
    return [
        WorkspaceMemberOut(
            user_id=user.id,
            email=user.email,
            role="global_admin" if user.role == "admin" else membership.role,
            is_global_admin=user.role == "admin",
            access_since=membership.created_at,
        )
        for membership, user in rows
    ]


@router.patch(
    "/clients/{client_id}/members/{user_id}",
    response_model=WorkspaceMemberOut,
)
def update_workspace_member_role(
    client_id: int,
    user_id: int,
    payload: WorkspaceMemberRoleUpdate,
    db: Session = Depends(get_database),
    current_user: User = Depends(get_current_user),
) -> WorkspaceMemberOut:
    require_workspace_admin(client_id, db, current_user)
    workspace_exists = (
        db.query(ClientWorkspace.id)
        .filter(ClientWorkspace.id == client_id)
        .with_for_update()
        .scalar()
    )
    if workspace_exists is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
    require_workspace_admin(client_id, db, current_user)
    membership = (
        db.query(ClientMembership)
        .filter(ClientMembership.workspace_id == client_id, ClientMembership.user_id == user_id)
        .one_or_none()
    )
    if membership is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace member not found")
    member = db.query(User).filter(User.id == user_id).one()
    if member.role == "admin":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Global administrator access is managed separately",
        )
    if user_id == current_user.id and payload.role != "workspace_admin":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You cannot remove your own workspace administrator access",
        )
    if membership.role == "workspace_admin" and payload.role != "workspace_admin":
        other_admin_exists = (
            db.query(ClientMembership.id)
            .join(User, ClientMembership.user_id == User.id)
            .filter(
                ClientMembership.workspace_id == client_id,
                ClientMembership.role == "workspace_admin",
                ClientMembership.user_id != user_id,
                User.is_active.is_(True),
            )
            .first()
            is not None
        )
        if not other_admin_exists:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A workspace must keep at least one workspace administrator",
            )

    membership.role = payload.role
    db.add(
        AuditLog(
            actor_user_id=current_user.id,
            client_id=client_id,
            action="workspace.member_role_changed",
            entity_type="client_membership",
            entity_id=str(membership.id),
        )
    )
    db.commit()
    db.refresh(membership)
    return WorkspaceMemberOut(
        user_id=member.id,
        email=member.email,
        role=membership.role,
        is_global_admin=False,
        access_since=membership.created_at,
    )


@router.delete(
    "/clients/{client_id}/members/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_workspace_member(
    client_id: int,
    user_id: int,
    db: Session = Depends(get_database),
    current_user: User = Depends(get_current_user),
) -> Response:
    require_workspace_admin(client_id, db, current_user)
    workspace_exists = (
        db.query(ClientWorkspace.id)
        .filter(ClientWorkspace.id == client_id)
        .with_for_update()
        .scalar()
    )
    if workspace_exists is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
    require_workspace_admin(client_id, db, current_user)

    membership = (
        db.query(ClientMembership)
        .filter(ClientMembership.workspace_id == client_id, ClientMembership.user_id == user_id)
        .one_or_none()
    )
    if membership is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace member not found")
    member = db.query(User).filter(User.id == user_id).one()
    if member.role == "admin":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Global administrator access is managed separately",
        )
    if user_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You cannot remove your own workspace access",
        )
    if membership.role == "workspace_admin":
        other_admin_exists = (
            db.query(ClientMembership.id)
            .join(User, ClientMembership.user_id == User.id)
            .filter(
                ClientMembership.workspace_id == client_id,
                ClientMembership.role == "workspace_admin",
                ClientMembership.user_id != user_id,
                User.is_active.is_(True),
            )
            .first()
            is not None
        )
        if not other_admin_exists:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A workspace must keep at least one workspace administrator",
            )

    membership_id = membership.id
    db.delete(membership)
    db.add(
        AuditLog(
            actor_user_id=current_user.id,
            client_id=client_id,
            action="workspace.member_access_revoked",
            entity_type="client_membership",
            entity_id=str(membership_id),
        )
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/clients/{client_id}", response_model=ClientOut)
def get_client(
    client_id: int,
    db: Session = Depends(get_database),
    current_user: User = Depends(get_current_user),
) -> ClientOut:
    require_client_membership(client_id, db, current_user)
    client = db.query(ClientWorkspace).filter(ClientWorkspace.id == client_id).one_or_none()
    if client is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
    workspace_role = "global_admin" if current_user.role == "admin" else (
        db.query(ClientMembership.role)
        .filter(ClientMembership.user_id == current_user.id, ClientMembership.workspace_id == client_id)
        .scalar()
    )
    return ClientOut.model_validate(client).model_copy(update={"workspace_role": workspace_role})


@router.post(
    "/clients/{client_id}/invitations",
    response_model=WorkspaceInvitationResult,
    status_code=status.HTTP_201_CREATED,
)
def invite_client_user(
    client_id: int,
    payload: ClientInvitationCreate,
    db: Session = Depends(get_database),
    current_user: User = Depends(get_current_user),
) -> WorkspaceInvitationResult:
    require_workspace_admin(client_id, db, current_user)
    if not settings.clerk_secret_key:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Invitation service is not configured")
    client = db.query(ClientWorkspace).filter(ClientWorkspace.id == client_id).one_or_none()
    if client is None or client.status != "active":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Active workspace not found")
    email = payload.email.strip().lower()
    expires_at = datetime.now(timezone.utc) + timedelta(days=7)
    frontend_origin = settings.frontend_origin.rstrip("/")
    try:
        response = httpx.post(
            "https://api.clerk.com/v1/invitations",
            headers={"Authorization": f"Bearer {settings.clerk_secret_key}"},
            json={
                "email_address": email,
                "redirect_url": f"{frontend_origin}/",
                "notify": True,
                "expires_in_days": 7,
                "public_metadata": {"client_id": client_id},
            },
            timeout=10,
        )
        response.raise_for_status()
        invitation_data = response.json()
        if not isinstance(invitation_data, dict):
            raise ValueError("Clerk returned an invalid invitation response")
        external_id = invitation_data.get("id")
    except httpx.HTTPStatusError as exc:
        clerk_error_code = None
        try:
            error_data = exc.response.json()
            errors = error_data.get("errors", []) if isinstance(error_data, dict) else []
            if errors and isinstance(errors[0], dict):
                code = errors[0].get("code")
                clerk_error_code = code if isinstance(code, str) else None
        except ValueError:
            pass
        logger.warning(
            "Clerk rejected invitation request: status=%s code=%s",
            exc.response.status_code,
            clerk_error_code,
        )
        if clerk_error_code in {"duplicate_record", "form_identifier_exists"}:
            existing_account_result = _add_existing_clerk_user_to_workspace(
                client_id=client_id,
                email=email,
                role=payload.role,
                current_user=current_user,
                db=db,
            )
            if existing_account_result is not None:
                return existing_account_result
            logger.warning(
                "Clerk reported a duplicate invitation, but no active verified account matched the requested email"
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Clerk rejected the invitation because a user or invitation record already exists, "
                    "but no active account with this verified email was found. Confirm the email and Clerk "
                    "instance. If the Clerk account was deleted or is not listed, contact Clerk support "
                    "to resolve the retained record."
                ),
            ) from exc
        detail = f"Clerk rejected the invitation (HTTP {exc.response.status_code})"
        if clerk_error_code:
            detail += f"; error code: {clerk_error_code}"
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=detail) from exc
    except httpx.RequestError as exc:
        logger.warning("Could not reach Clerk to create invitation: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not reach Clerk to send the invitation",
        ) from exc
    except ValueError as exc:
        logger.warning("Clerk returned an invalid invitation response")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Clerk returned an invalid invitation response",
        ) from exc
    if not isinstance(external_id, str) or not external_id:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Identity provider returned an invalid invitation")

    invitation = ClientInvitation(
        external_invitation_id=external_id,
        email=email,
        client_id=client_id,
        role=payload.role,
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
    return WorkspaceInvitationResult(
        status="invited",
        email=invitation.email,
        client_id=invitation.client_id,
        role=invitation.role,
        expires_at=invitation.expires_at,
    )


