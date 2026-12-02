from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_database, require_admin, require_client_membership
from app.models import Category, CategoryTemplate, ClassificationEvent, ClientWorkspace, Transaction, User
from app.schemas import CategoryCreate, CategoryOut, CategoryUpdate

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


@router.patch(
    "/clients/{client_id}/categories/{category_id}",
    response_model=CategoryOut,
)
def update_category(
    client_id: int,
    category_id: int,
    payload: CategoryUpdate,
    db: Session = Depends(get_database),
    current_user: User = Depends(get_current_user),
) -> Category:
    require_client_membership(client_id, db, current_user)
    category = (
        db.query(Category)
        .filter(Category.id == category_id, Category.client_id == client_id)
        .one_or_none()
    )
    if category is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found")
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Category name is required")
    category.name = name
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Category already exists") from exc
    db.refresh(category)
    return category


@router.delete(
    "/clients/{client_id}/categories/{category_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_category(
    client_id: int,
    category_id: int,
    db: Session = Depends(get_database),
    current_user: User = Depends(get_current_user),
) -> Response:
    require_client_membership(client_id, db, current_user)
    category = (
        db.query(Category)
        .filter(Category.id == category_id, Category.client_id == client_id)
        .one_or_none()
    )
    if category is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found")
    is_used = (
        db.query(Transaction.id)
        .filter(Transaction.category_id == category_id)
        .first()
        is not None
    ) or (
        db.query(ClassificationEvent.id)
        .filter(
            (ClassificationEvent.old_category_id == category_id)
            | (ClassificationEvent.new_category_id == category_id)
        )
        .first()
        is not None
    )
    if is_used:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Category has transaction history and cannot be deleted",
        )
    db.delete(category)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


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
