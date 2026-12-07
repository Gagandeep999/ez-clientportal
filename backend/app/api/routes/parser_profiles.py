from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_database, require_admin, require_workspace_admin
from app.models import ClientWorkspace, ImportBatch, ImportDraft, ParserProfile, User
from app.schemas import ParserProfileCopy, ParserProfileCreate, ParserProfileOut, ParserProfileUpdate

router = APIRouter(prefix="/admin/parser-profiles", tags=["parser profiles"])


@router.get("", response_model=list[ParserProfileOut])
def list_parser_profiles(
    client_id: int,
    db: Session = Depends(get_database),
    current_user: User = Depends(get_current_user),
) -> list[ParserProfile]:
    require_workspace_admin(client_id, db, current_user)
    _require_workspace(client_id, db)
    return (
        db.query(ParserProfile)
        .filter(ParserProfile.client_id == client_id)
        .order_by(ParserProfile.name.asc())
        .all()
    )


@router.post("", response_model=ParserProfileOut, status_code=status.HTTP_201_CREATED)
def create_parser_profile(
    payload: ParserProfileCreate,
    db: Session = Depends(get_database),
    current_user: User = Depends(get_current_user),
) -> ParserProfile:
    require_workspace_admin(payload.client_id, db, current_user)
    _require_workspace(payload.client_id, db)
    profile = ParserProfile(
        client_id=payload.client_id,
        name=payload.name.strip(),
        configuration=payload.configuration.model_dump(),
    )
    db.add(profile)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A parser profile with this name already exists in the workspace",
        ) from exc
    db.refresh(profile)
    return profile


@router.post(
    "/{profile_id}/copy",
    response_model=ParserProfileOut,
    status_code=status.HTTP_201_CREATED,
)
def copy_parser_profile(
    profile_id: int,
    payload: ParserProfileCopy,
    db: Session = Depends(get_database),
    _current_user: User = Depends(require_admin),
) -> ParserProfile:
    source = db.query(ParserProfile).filter(ParserProfile.id == profile_id).one_or_none()
    if source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parser profile not found")
    _require_workspace(payload.client_id, db)
    if source.client_id == payload.client_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Choose a different destination workspace",
        )
    copied = ParserProfile(
        client_id=payload.client_id,
        name=source.name,
        configuration=source.configuration.copy(),
        is_active=source.is_active,
    )
    db.add(copied)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A parser profile with this name already exists in the destination workspace",
        ) from exc
    db.refresh(copied)
    return copied


@router.patch("/{profile_id}", response_model=ParserProfileOut)
def update_parser_profile(
    profile_id: int,
    payload: ParserProfileUpdate,
    db: Session = Depends(get_database),
    current_user: User = Depends(get_current_user),
) -> ParserProfile:
    profile = db.query(ParserProfile).filter(ParserProfile.id == profile_id).one_or_none()
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parser profile not found")
    require_workspace_admin(profile.client_id, db, current_user)
    changes = payload.model_dump(exclude_unset=True)
    if "name" in changes and changes["name"] is not None:
        profile.name = changes["name"].strip()
    if "configuration" in changes and changes["configuration"] is not None:
        profile.configuration = payload.configuration.model_dump()
    if "is_active" in changes and changes["is_active"] is not None:
        profile.is_active = changes["is_active"]
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A parser profile with this name already exists in the workspace",
        ) from exc
    db.refresh(profile)
    return profile


@router.delete("/{profile_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_parser_profile(
    profile_id: int,
    db: Session = Depends(get_database),
    current_user: User = Depends(get_current_user),
) -> Response:
    profile = db.query(ParserProfile).filter(ParserProfile.id == profile_id).one_or_none()
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parser profile not found")
    require_workspace_admin(profile.client_id, db, current_user)
    is_referenced = (
        db.query(ImportBatch.id).filter(ImportBatch.parser_profile_id == profile_id).first()
        or db.query(ImportDraft.id).filter(ImportDraft.parser_profile_id == profile_id).first()
    )
    if is_referenced:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This profile is referenced by import history or a draft. Disable it instead.",
        )
    db.delete(profile)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This profile is referenced by import history or a draft. Disable it instead.",
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _require_workspace(client_id: int, db: Session) -> ClientWorkspace:
    workspace = db.query(ClientWorkspace).filter(ClientWorkspace.id == client_id).one_or_none()
    if workspace is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
    return workspace
