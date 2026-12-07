import csv
import io
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response, StreamingResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_database, require_client_membership, require_workspace_admin
from app.models import (
    AuditLog,
    Category,
    ClassificationEvent,
    ImportDraftRow,
    Transaction,
    TransactionNote,
    User,
)
from app.schemas import (
    TransactionCategoryUpdate,
    TransactionExportRequest,
    TransactionNoteCreate,
    TransactionNoteOut,
    TransactionOut,
    TransactionPage,
    TransactionProgress,
    TransactionTaxIncludedUpdate,
)

router = APIRouter(tags=["transactions"])


def _safe_csv_text(value: str | None) -> str:
    if value is None:
        return ""
    if value.lstrip().startswith(("=", "+", "-", "@")):
        return f"'{value}"
    return value


def _transaction_out(
    transaction: Transaction,
    category_name: str | None,
    notes: list[TransactionNote],
) -> TransactionOut:
    return TransactionOut(
        id=transaction.id,
        client_id=transaction.client_id,
        transaction_date=transaction.transaction_date,
        description=transaction.description,
        amount=transaction.amount,
        account_name=transaction.account_name,
        tax_included=transaction.tax_included,
        category_id=transaction.category_id,
        category_name=category_name,
        notes=[TransactionNoteOut.model_validate(note) for note in notes],
    )


@router.get("/clients/{client_id}/transactions", response_model=TransactionPage)
def list_transactions(
    client_id: int,
    status_filter: str | None = Query(default=None, alias="status", pattern="^(categorized|uncategorized)$"),
    category_id: int | None = None,
    account_name: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    search: str | None = Query(default=None, max_length=200),
    sort_by: Literal["transaction_date", "description", "amount", "category"] = "transaction_date",
    sort_order: Literal["asc", "desc"] = "desc",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_database),
    current_user: User = Depends(get_current_user),
) -> TransactionPage:
    require_client_membership(client_id, db, current_user)
    if date_from and date_to and date_from > date_to:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Start date must be on or before end date")
    query = (
        db.query(Transaction)
        .outerjoin(
            Category,
            (Transaction.category_id == Category.id) & (Category.client_id == Transaction.client_id),
        )
        .filter(Transaction.client_id == client_id)
    )
    if status_filter == "categorized":
        query = query.filter(Transaction.category_id.is_not(None))
    elif status_filter == "uncategorized":
        query = query.filter(Transaction.category_id.is_(None))
    if category_id is not None:
        query = query.filter(Transaction.category_id == category_id)
    if account_name:
        query = query.filter(Transaction.account_name == account_name)
    if date_from:
        query = query.filter(Transaction.transaction_date >= date_from)
    if date_to:
        query = query.filter(Transaction.transaction_date <= date_to)
    if search:
        query = query.filter(Transaction.description.ilike(f"%{search.strip()}%"))

    total = query.with_entities(func.count(Transaction.id)).scalar() or 0
    sortable_columns = {
        "transaction_date": Transaction.transaction_date,
        "description": Transaction.description,
        "amount": Transaction.amount,
        "category": Category.name,
    }
    sort_column = sortable_columns[sort_by]
    ordered_column = sort_column.asc() if sort_order == "asc" else sort_column.desc()
    transactions = (
        query.order_by(ordered_column, Transaction.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    transaction_ids = [transaction.id for transaction in transactions]
    categories = {
        category.id: category.name
        for category in db.query(Category).filter(Category.client_id == client_id).all()
    }
    notes_by_transaction: dict[int, list[TransactionNote]] = {transaction_id: [] for transaction_id in transaction_ids}
    if transaction_ids:
        notes = (
            db.query(TransactionNote)
            .filter(TransactionNote.transaction_id.in_(transaction_ids))
            .order_by(TransactionNote.created_at.asc())
            .all()
        )
        for note in notes:
            notes_by_transaction[note.transaction_id].append(note)

    return TransactionPage(
        items=[
            _transaction_out(
                transaction,
                categories.get(transaction.category_id),
                notes_by_transaction[transaction.id],
            )
            for transaction in transactions
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/clients/{client_id}/transactions/progress", response_model=TransactionProgress)
def get_transaction_progress(
    client_id: int,
    db: Session = Depends(get_database),
    current_user: User = Depends(get_current_user),
) -> TransactionProgress:
    require_client_membership(client_id, db, current_user)
    total, categorized = (
        db.query(func.count(Transaction.id), func.count(Transaction.category_id))
        .filter(Transaction.client_id == client_id)
        .one()
    )
    return TransactionProgress(total=total, categorized=categorized, remaining=total - categorized)


@router.get("/clients/{client_id}/transactions/accounts", response_model=list[str])
def list_transaction_accounts(
    client_id: int,
    db: Session = Depends(get_database),
    current_user: User = Depends(get_current_user),
) -> list[str]:
    require_client_membership(client_id, db, current_user)
    return [
        row[0]
        for row in (
            db.query(Transaction.account_name)
            .filter(Transaction.client_id == client_id, Transaction.account_name.is_not(None))
            .distinct()
            .order_by(Transaction.account_name.asc())
            .all()
        )
    ]


@router.patch("/transactions/{transaction_id}/category", response_model=TransactionOut)
def update_transaction_category(
    transaction_id: int,
    payload: TransactionCategoryUpdate,
    db: Session = Depends(get_database),
    current_user: User = Depends(get_current_user),
) -> TransactionOut:
    transaction = db.query(Transaction).filter(Transaction.id == transaction_id).one_or_none()
    if transaction is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transaction not found")
    require_client_membership(transaction.client_id, db, current_user)

    if payload.category_id is not None:
        category = (
            db.query(Category)
            .filter(Category.id == payload.category_id, Category.client_id == transaction.client_id)
            .one_or_none()
        )
        if category is None:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Category is not in this workspace")
        category_name = category.name
    else:
        category_name = None

    old_category_id = transaction.category_id
    transaction.category_id = payload.category_id
    transaction.category_updated_by_user_id = current_user.id
    transaction.category_updated_at = func.now()
    db.add(
        ClassificationEvent(
            transaction_id=transaction.id,
            client_id=transaction.client_id,
            actor_user_id=current_user.id,
            old_category_id=old_category_id,
            new_category_id=payload.category_id,
        )
    )
    db.add(
        AuditLog(
            actor_user_id=current_user.id,
            client_id=transaction.client_id,
            action="transaction.category_changed",
            entity_type="transaction",
            entity_id=str(transaction.id),
        )
    )
    db.commit()
    db.refresh(transaction)
    notes = (
        db.query(TransactionNote)
        .filter(TransactionNote.transaction_id == transaction.id)
        .order_by(TransactionNote.created_at.asc())
        .all()
    )
    return _transaction_out(transaction, category_name, notes)


@router.delete("/admin/transactions/{transaction_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_transaction(
    transaction_id: int,
    db: Session = Depends(get_database),
    current_user: User = Depends(get_current_user),
) -> Response:
    transaction = db.query(Transaction).filter(Transaction.id == transaction_id).one_or_none()
    if transaction is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transaction not found")
    require_workspace_admin(transaction.client_id, db, current_user)

    db.query(ImportDraftRow).filter(
        ImportDraftRow.duplicate_transaction_id == transaction_id
    ).update({ImportDraftRow.duplicate_transaction_id: None}, synchronize_session=False)
    db.query(TransactionNote).filter(TransactionNote.transaction_id == transaction_id).delete(
        synchronize_session=False
    )
    db.query(ClassificationEvent).filter(ClassificationEvent.transaction_id == transaction_id).delete(
        synchronize_session=False
    )
    db.add(
        AuditLog(
            actor_user_id=current_user.id,
            client_id=transaction.client_id,
            action="transaction.deleted",
            entity_type="transaction",
            entity_id=str(transaction.id),
        )
    )
    db.delete(transaction)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch("/transactions/{transaction_id}/tax-included", response_model=TransactionOut)
def update_transaction_tax_included(
    transaction_id: int,
    payload: TransactionTaxIncludedUpdate,
    db: Session = Depends(get_database),
    current_user: User = Depends(get_current_user),
) -> TransactionOut:
    transaction = db.query(Transaction).filter(Transaction.id == transaction_id).one_or_none()
    if transaction is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transaction not found")
    require_client_membership(transaction.client_id, db, current_user)

    transaction.tax_included = payload.tax_included
    db.add(
        AuditLog(
            actor_user_id=current_user.id,
            client_id=transaction.client_id,
            action="transaction.tax_included_changed",
            entity_type="transaction",
            entity_id=str(transaction.id),
        )
    )
    db.commit()
    db.refresh(transaction)
    category_name = None
    if transaction.category_id is not None:
        category_name = (
            db.query(Category.name)
            .filter(Category.id == transaction.category_id, Category.client_id == transaction.client_id)
            .scalar()
        )
    notes = (
        db.query(TransactionNote)
        .filter(TransactionNote.transaction_id == transaction.id)
        .order_by(TransactionNote.created_at.asc())
        .all()
    )
    return _transaction_out(transaction, category_name, notes)


@router.post(
    "/transactions/{transaction_id}/notes",
    response_model=TransactionNoteOut,
    status_code=status.HTTP_201_CREATED,
)
def add_transaction_note(
    transaction_id: int,
    payload: TransactionNoteCreate,
    db: Session = Depends(get_database),
    current_user: User = Depends(get_current_user),
) -> TransactionNote:
    transaction = db.query(Transaction).filter(Transaction.id == transaction_id).one_or_none()
    if transaction is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transaction not found")
    require_client_membership(transaction.client_id, db, current_user)
    note = TransactionNote(
        transaction_id=transaction.id,
        author_user_id=current_user.id,
        body=payload.body.strip(),
    )
    if not note.body:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Note cannot be empty")
    db.add(note)
    db.add(
        AuditLog(
            actor_user_id=current_user.id,
            client_id=transaction.client_id,
            action="transaction.note_added",
            entity_type="transaction",
            entity_id=str(transaction.id),
        )
    )
    db.commit()
    db.refresh(note)
    return note


@router.post("/admin/clients/{client_id}/transactions/export")
def export_selected_transactions(
    client_id: int,
    payload: TransactionExportRequest,
    db: Session = Depends(get_database),
    current_user: User = Depends(get_current_user),
) -> StreamingResponse:
    require_workspace_admin(client_id, db, current_user)
    transaction_ids = set(payload.transaction_ids)
    if len(transaction_ids) != len(payload.transaction_ids):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Transaction selection contains duplicates")
    transactions = (
        db.query(Transaction)
        .filter(Transaction.client_id == client_id, Transaction.id.in_(transaction_ids))
        .order_by(Transaction.transaction_date, Transaction.id)
        .all()
    )
    if len(transactions) != len(transaction_ids):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="One or more selected transactions were not found")

    category_names = {
        category.id: category.name
        for category in db.query(Category).filter(Category.client_id == client_id).all()
    }
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["Date", "Description", "Amount", "Account", "Category", "Tax Included"])
    for transaction in transactions:
        writer.writerow(
            [
                transaction.transaction_date.isoformat(),
                _safe_csv_text(transaction.description),
                f"{transaction.amount:.2f}",
                _safe_csv_text(transaction.account_name),
                _safe_csv_text(category_names.get(transaction.category_id)),
                "Yes" if transaction.tax_included else "No",
            ]
        )
    db.add(
        AuditLog(
            actor_user_id=current_user.id,
            client_id=client_id,
            action="transactions.exported",
            entity_type="transaction_selection",
            entity_id=",".join(str(item) for item in sorted(transaction_ids)),
        )
    )
    db.commit()
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="client-{client_id}-transactions.csv"'},
    )
