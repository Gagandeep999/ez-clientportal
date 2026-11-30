from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_database, require_admin
from app.models import ImportBatch, ImportDraft, ParserProfile, User
from app.schemas import ParserProfileCreate, ParserProfileOut, ParserProfileUpdate

router = APIRouter(prefix="/admin/parser-profiles", tags=["parser profiles"])


@router.get("", response_model=list[ParserProfileOut])
def list_parser_profiles(
    db: Session = Depends(get_database),
    _current_user: User = Depends(require_admin),
) -> list[ParserProfile]:
    return db.query(ParserProfile).order_by(ParserProfile.name.asc()).all()


@router.post("", response_model=ParserProfileOut, status_code=status.HTTP_201_CREATED)
def create_parser_profile(
    payload: ParserProfileCreate,
    db: Session = Depends(get_database),
    _current_user: User = Depends(require_admin),
) -> ParserProfile:
    profile = ParserProfile(name=payload.name.strip(), configuration=payload.configuration.model_dump())
    db.add(profile)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A parser profile with this name exists") from exc
    db.refresh(profile)
    return profile


@router.patch("/{profile_id}", response_model=ParserProfileOut)
def update_parser_profile(
    profile_id: int,
    payload: ParserProfileUpdate,
    db: Session = Depends(get_database),
    _current_user: User = Depends(require_admin),
) -> ParserProfile:
    profile = db.query(ParserProfile).filter(ParserProfile.id == profile_id).one_or_none()
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parser profile not found")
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
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A parser profile with this name exists") from exc
    db.refresh(profile)
    return profile


@router.delete("/{profile_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_parser_profile(
    profile_id: int,
    db: Session = Depends(get_database),
    _current_user: User = Depends(require_admin),
) -> Response:
    profile = db.query(ParserProfile).filter(ParserProfile.id == profile_id).one_or_none()
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parser profile not found")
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
