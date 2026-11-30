from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_database, require_admin, require_client_membership
from app.models import Category, CategoryTemplate, ClientWorkspace, User
from app.schemas import CategoryCreate, CategoryOut

router = APIRouter(tags=["categories"])


@router.get("/clients/{client_id}/categories", response_model=list[CategoryOut])
def list_categories(
    client_id: int,
    db: Session = Depends(get_database),
    current_user: User = Depends(get_current_user),
) -> list[Category]:
    require_client_membership(client_id, db, current_user)
    return (
        db.query(Category)
        .filter(Category.client_id == client_id)
        .order_by(Category.name.asc())
        .all()
    )


@router.post("/clients/{client_id}/categories", response_model=CategoryOut, status_code=status.HTTP_201_CREATED)
def create_category(
    client_id: int,
    payload: CategoryCreate,
    db: Session = Depends(get_database),
    current_user: User = Depends(get_current_user),
) -> Category:
    require_client_membership(client_id, db, current_user)
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Category name is required")
    category = Category(client_id=client_id, name=name)
    db.add(category)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Category already exists") from exc
    db.refresh(category)
    return category


@router.get("/admin/category-templates", response_model=list[CategoryOut])
def list_category_templates(
    db: Session = Depends(get_database),
    _current_user: User = Depends(require_admin),
) -> list[CategoryTemplate]:
    return db.query(CategoryTemplate).filter(CategoryTemplate.is_active.is_(True)).order_by(CategoryTemplate.name).all()


@router.post("/admin/category-templates", response_model=CategoryOut, status_code=status.HTTP_201_CREATED)
def create_category_template(
    payload: CategoryCreate,
    db: Session = Depends(get_database),
    _current_user: User = Depends(require_admin),
) -> CategoryTemplate:
    template = CategoryTemplate(name=payload.name.strip())
    db.add(template)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Template already exists") from exc
    db.refresh(template)
    return template
