from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_database, require_workspace_admin
from app.core.config import settings
from app.categorization import match_auto_category_rule
from app.importing import parse_csv
from app.maintenance import purge_expired_import_drafts
from app.models import (
    AuditLog,
    AutoCategoryRule,
    ClientWorkspace,
    ImportBatch,
    ImportDraft,
    ImportDraftRow,
    ParserProfile,
    Transaction,
    User,
)
from app.schemas import ImportCommitOut, ImportCommitRequest, ImportPreviewOut, ImportPreviewRow

router = APIRouter(tags=["imports"])


@router.post(
    "/clients/{client_id}/imports/preview",
    response_model=ImportPreviewOut,
    status_code=status.HTTP_201_CREATED,
)
async def preview_import(
    client_id: int,
    parser_profile_id: int = Form(),
    file: UploadFile = File(),
    db: Session = Depends(get_database),
    current_user: User = Depends(get_current_user),
) -> ImportPreviewOut:
    client = db.query(ClientWorkspace).filter(ClientWorkspace.id == client_id).one_or_none()
    if client is None or client.status != "active":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Active workspace not found")
    require_workspace_admin(client_id, db, current_user)
    purge_expired_import_drafts(db)
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail="Upload a CSV file")
    profile = (
        db.query(ParserProfile)
        .filter(
            ParserProfile.id == parser_profile_id,
            ParserProfile.client_id == client_id,
            ParserProfile.is_active.is_(True),
        )
        .one_or_none()
    )
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Active parser profile not found")

    content = await file.read(settings.max_upload_bytes + 1)
    if len(content) > settings.max_upload_bytes:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="CSV exceeds the upload size limit")
    try:
        parsed_rows = parse_csv(content, profile.configuration)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    if not parsed_rows:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="CSV contains no transaction rows")

    expires_at = datetime.now(timezone.utc) + timedelta(hours=settings.import_draft_ttl_hours)
    draft = ImportDraft(
        client_id=client_id,
        parser_profile_id=profile.id,
        created_by_user_id=current_user.id,
        expires_at=expires_at,
    )
    db.add(draft)
    db.flush()

    seen_fingerprints: set[str] = set()
    response_rows: list[ImportPreviewRow] = []
    for row in parsed_rows:
        matching_transaction = None
        is_duplicate = False
        if row.fingerprint:
            matching_transaction = (
                db.query(Transaction)
                .filter(
                    Transaction.client_id == client_id,
                    Transaction.fingerprint == row.fingerprint,
                )
                .first()
            )
            is_duplicate = matching_transaction is not None or row.fingerprint in seen_fingerprints
            seen_fingerprints.add(row.fingerprint)
        draft_row = ImportDraftRow(
            draft_id=draft.id,
            row_number=row.row_number,
            transaction_date=row.transaction_date,
            description=row.description,
            amount=row.amount,
            account_name=row.account_name,
            fingerprint=row.fingerprint,
            errors=row.errors,
            is_likely_duplicate=is_duplicate,
            duplicate_transaction_id=matching_transaction.id if matching_transaction else None,
        )
        db.add(draft_row)
        db.flush()
        response_rows.append(
            ImportPreviewRow(
                id=draft_row.id,
                row_number=row.row_number,
                transaction_date=row.transaction_date,
                description=row.description,
                amount=row.amount,
                account_name=row.account_name,
                errors=row.errors,
                likely_duplicate=is_duplicate,
            )
        )

    db.commit()
    valid_count = sum(not row.errors for row in parsed_rows)
    return ImportPreviewOut(
        draft_id=draft.id,
        total_rows=len(parsed_rows),
        valid_rows=valid_count,
        invalid_rows=len(parsed_rows) - valid_count,
        likely_duplicates=sum(row.likely_duplicate for row in response_rows),
        rows=response_rows,
    )


@router.post("/imports/{draft_id}/commit", response_model=ImportCommitOut)
def commit_import(
    draft_id: int,
    payload: ImportCommitRequest,
    db: Session = Depends(get_database),
    current_user: User = Depends(get_current_user),
) -> ImportCommitOut:
    draft = db.query(ImportDraft).filter(ImportDraft.id == draft_id).one_or_none()
    now = datetime.now(timezone.utc)
    if draft is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Import preview not found")
    require_workspace_admin(draft.client_id, db, current_user)
    if draft.committed_at is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Import preview was already committed")
    if draft.expires_at.replace(tzinfo=timezone.utc) <= now:
        db.delete(draft)
        db.commit()
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="Import preview has expired")

    rows = db.query(ImportDraftRow).filter(ImportDraftRow.draft_id == draft.id).order_by(ImportDraftRow.row_number).all()
    selected_duplicates = set(payload.include_duplicate_row_ids)
    duplicate_ids = {row.id for row in rows if row.is_likely_duplicate and not row.errors}
    if selected_duplicates - duplicate_ids:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Only valid duplicate rows from this preview can be selected",
        )
    rows_to_import = [
        row
        for row in rows
        if not row.errors and (not row.is_likely_duplicate or row.id in selected_duplicates)
    ]
    if not rows_to_import:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="No valid rows selected for import")

    batch = ImportBatch(
        client_id=draft.client_id,
        uploaded_by_user_id=current_user.id,
        parser_profile_id=draft.parser_profile_id,
        accepted_count=len(rows_to_import),
    )
    db.add(batch)
    db.flush()
    auto_category_rules = (
        db.query(AutoCategoryRule)
        .filter(AutoCategoryRule.client_id == draft.client_id)
        .order_by(AutoCategoryRule.priority, AutoCategoryRule.id)
        .all()
    )
    for row in rows_to_import:
        if row.transaction_date is None or row.description is None or row.amount is None or row.fingerprint is None:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Import preview contains incomplete rows")
        category_id = match_auto_category_rule(row.description, auto_category_rules)
        db.add(
            Transaction(
                client_id=draft.client_id,
                import_batch_id=batch.id,
                source_row_number=row.row_number,
                transaction_date=row.transaction_date,
                description=row.description,
                amount=Decimal(row.amount),
                account_name=row.account_name,
                fingerprint=row.fingerprint,
                duplicate_reviewed=row.is_likely_duplicate,
                category_id=category_id,
                category_updated_by_user_id=current_user.id if category_id is not None else None,
                category_updated_at=now if category_id is not None else None,
            )
        )

    draft.committed_at = now
    db.add(
        AuditLog(
            actor_user_id=current_user.id,
            client_id=draft.client_id,
            action="transactions.imported",
            entity_type="import_batch",
            entity_id=str(batch.id),
        )
    )
    db.commit()
    return ImportCommitOut(
        batch_id=batch.id,
        imported_count=len(rows_to_import),
        skipped_duplicate_count=len(duplicate_ids - selected_duplicates),
    )


