from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import Mock

import httpx

from app.api import deps as auth_deps
from app.api.routes import clients as clients_route
from app.core.config import settings
from app.importing import fingerprint_transaction
from app.models import (
    AuditLog,
    Category,
    ClassificationEvent,
    ClientInvitation,
    ClientMembership,
    ClientWorkspace,
    ImportBatch,
    ImportDraft,
    ImportDraftRow,
    ParserProfile,
    Transaction,
    TransactionNote,
    User,
)


def _create_user(db, role: str, suffix: str) -> User:
    user = User(external_subject=f"subject-{suffix}", email=f"{suffix}@example.test", role=role)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def test_admin_workspace_creation_assigns_unique_three_character_codes(api_context, override_user):
    client, sessions = api_context
    with sessions() as db:
        admin = _create_user(db, "admin", "workspace-code-admin")

    override_user(admin)
    first = client.post("/api/clients", json={"name": "First workspace"})
    second = client.post("/api/clients", json={"name": "Second workspace"})

    assert first.status_code == 201
    assert second.status_code == 201
    first_code = first.json()["workspace_code"]
    second_code = second.json()["workspace_code"]
    assert len(first_code) == 3
    assert first_code.isalnum() and first_code == first_code.upper()
    assert second_code != first_code


def test_client_cannot_access_another_workspace_transactions(api_context, override_user):
    client, sessions = api_context
    with sessions() as db:
        first = ClientWorkspace(name="First")
        second = ClientWorkspace(name="Second")
        user = _create_user(db, "client", "one")
        db.add_all([first, second])
        db.commit()
        db.refresh(first)
        db.refresh(second)
        db.add(ClientMembership(user_id=user.id, workspace_id=first.id))
        db.commit()

    override_user(user)
    response = client.get(f"/api/clients/{second.id}/transactions")

    assert response.status_code == 403


def test_admin_can_delete_workspace_data_and_its_profiles(api_context, override_user):
    client, sessions = api_context
    with sessions() as db:
        admin = _create_user(db, "admin", "delete-workspace-admin")
        member = _create_user(db, "client", "delete-workspace-member")
        workspace = ClientWorkspace(name="Workspace to delete")
        other_workspace = ClientWorkspace(name="Workspace to keep")
        db.add_all([workspace, other_workspace])
        db.commit()
        db.refresh(workspace)
        db.refresh(other_workspace)
        profile = ParserProfile(
            client_id=workspace.id,
            name="Workspace profile",
            configuration={"columns": {}},
        )
        other_profile = ParserProfile(
            client_id=other_workspace.id,
            name="Workspace profile",
            configuration={"columns": {}},
        )
        db.add_all([profile, other_profile])
        db.commit()
        db.refresh(profile)
        db.refresh(other_profile)

        category = Category(client_id=workspace.id, name="Food")
        other_category = Category(client_id=other_workspace.id, name="Travel")
        db.add_all([category, other_category, ClientMembership(user_id=member.id, workspace_id=workspace.id)])
        db.flush()
        workspace_batch = ImportBatch(
            client_id=workspace.id,
            uploaded_by_user_id=admin.id,
            parser_profile_id=profile.id,
            accepted_count=1,
        )
        other_batch = ImportBatch(
            client_id=other_workspace.id,
            uploaded_by_user_id=admin.id,
            parser_profile_id=other_profile.id,
            accepted_count=1,
        )
        db.add_all([workspace_batch, other_batch])
        db.flush()
        transaction = Transaction(
            client_id=workspace.id,
            import_batch_id=workspace_batch.id,
            source_row_number=2,
            transaction_date=date(2026, 10, 1),
            description="Workspace transaction",
            amount=Decimal("-5.00"),
            fingerprint="a" * 64,
            category_id=category.id,
        )
        other_transaction = Transaction(
            client_id=other_workspace.id,
            import_batch_id=other_batch.id,
            source_row_number=2,
            transaction_date=date(2026, 10, 2),
            description="Other transaction",
            amount=Decimal("-6.00"),
            fingerprint="b" * 64,
            category_id=other_category.id,
        )
        db.add_all([transaction, other_transaction])
        db.flush()
        draft = ImportDraft(
            client_id=workspace.id,
            parser_profile_id=profile.id,
            created_by_user_id=admin.id,
            expires_at=datetime.now(timezone.utc) + timedelta(days=1),
        )
        invitation = ClientInvitation(
            external_invitation_id="delete-workspace-invitation",
            email=member.email,
            client_id=workspace.id,
            invited_by_user_id=admin.id,
            expires_at=datetime.now(timezone.utc) + timedelta(days=1),
        )
        db.add_all(
            [
                draft,
                invitation,
                TransactionNote(transaction_id=transaction.id, author_user_id=admin.id, body="Remove with workspace"),
                ClassificationEvent(
                    transaction_id=transaction.id,
                    client_id=workspace.id,
                    actor_user_id=admin.id,
                    new_category_id=category.id,
                ),
                AuditLog(
                    actor_user_id=admin.id,
                    client_id=workspace.id,
                    action="workspace.test",
                    entity_type="client_workspace",
                    entity_id=str(workspace.id),
                ),
            ]
        )
        db.flush()
        db.add(
            ImportDraftRow(
                draft_id=draft.id,
                row_number=1,
                errors=[],
                is_likely_duplicate=True,
                duplicate_transaction_id=transaction.id,
            )
        )
        db.commit()

    override_user(member)
    forbidden = client.delete(f"/api/clients/{workspace.id}")
    assert forbidden.status_code == 403

    override_user(admin)
    deleted = client.delete(f"/api/clients/{workspace.id}")

    assert deleted.status_code == 204
    with sessions() as db:
        assert db.query(ClientWorkspace).filter(ClientWorkspace.id == workspace.id).one_or_none() is None
        assert db.query(Transaction).filter(Transaction.client_id == workspace.id).count() == 0
        assert db.query(TransactionNote).filter(TransactionNote.transaction_id == transaction.id).count() == 0
        assert db.query(ClassificationEvent).filter(ClassificationEvent.client_id == workspace.id).count() == 0
        assert db.query(ImportBatch).filter(ImportBatch.client_id == workspace.id).count() == 0
        assert db.query(ImportDraft).filter(ImportDraft.client_id == workspace.id).count() == 0
        assert db.query(ImportDraftRow).filter(ImportDraftRow.draft_id == draft.id).count() == 0
        assert db.query(Category).filter(Category.client_id == workspace.id).count() == 0
        assert db.query(ClientMembership).filter(ClientMembership.workspace_id == workspace.id).count() == 0
        assert db.query(ClientInvitation).filter(ClientInvitation.client_id == workspace.id).count() == 0
        assert db.query(ParserProfile).filter(ParserProfile.id == profile.id).one_or_none() is None
        assert db.query(ParserProfile).filter(ParserProfile.id == other_profile.id).one_or_none() is not None
        assert db.query(Transaction).filter(Transaction.id == other_transaction.id).one_or_none() is not None
        assert db.query(ImportBatch).filter(ImportBatch.id == other_batch.id).one_or_none() is not None
        detached_audit = db.query(AuditLog).filter(AuditLog.action == "workspace.test").one()
        assert detached_audit.client_id is None
        assert db.query(AuditLog).filter(AuditLog.action == "workspace.deleted").count() == 1


def test_admin_can_delete_transaction_and_related_records(api_context, override_user):
    client, sessions = api_context
    with sessions() as db:
        admin = _create_user(db, "admin", "delete-transaction-admin")
        member = _create_user(db, "client", "delete-transaction-member")
        workspace = ClientWorkspace(name="Delete transaction")
        db.add(workspace)
        db.commit()
        db.refresh(workspace)
        profile = ParserProfile(
            client_id=workspace.id,
            name="Delete transaction profile",
            configuration={"columns": {}},
        )
        db.add(profile)
        db.commit()
        db.refresh(profile)
        db.add(ClientMembership(user_id=member.id, workspace_id=workspace.id))
        category = Category(client_id=workspace.id, name="Food")
        db.add(category)
        db.flush()
        batch = ImportBatch(
            client_id=workspace.id,
            uploaded_by_user_id=admin.id,
            parser_profile_id=profile.id,
            accepted_count=1,
        )
        db.add(batch)
        db.flush()
        transaction = Transaction(
            client_id=workspace.id,
            import_batch_id=batch.id,
            source_row_number=2,
            transaction_date=date(2026, 10, 1),
            description="Delete this transaction",
            amount=Decimal("-5.00"),
            fingerprint="c" * 64,
            category_id=category.id,
        )
        db.add(transaction)
        db.flush()
        draft = ImportDraft(
            client_id=workspace.id,
            parser_profile_id=profile.id,
            created_by_user_id=admin.id,
            expires_at=datetime.now(timezone.utc) + timedelta(days=1),
        )
        db.add(draft)
        db.flush()
        db.add_all(
            [
                ImportDraftRow(
                    draft_id=draft.id,
                    row_number=1,
                    errors=[],
                    is_likely_duplicate=True,
                    duplicate_transaction_id=transaction.id,
                ),
                TransactionNote(transaction_id=transaction.id, author_user_id=admin.id, body="Remove with transaction"),
                ClassificationEvent(
                    transaction_id=transaction.id,
                    client_id=workspace.id,
                    actor_user_id=admin.id,
                    new_category_id=category.id,
                ),
            ]
        )
        db.commit()

    override_user(member)
    forbidden = client.delete(f"/api/admin/transactions/{transaction.id}")
    assert forbidden.status_code == 403

    override_user(admin)
    deleted = client.delete(f"/api/admin/transactions/{transaction.id}")

    assert deleted.status_code == 204
    with sessions() as db:
        assert db.query(Transaction).filter(Transaction.id == transaction.id).one_or_none() is None
        assert db.query(TransactionNote).filter(TransactionNote.transaction_id == transaction.id).count() == 0
        assert db.query(ClassificationEvent).filter(ClassificationEvent.transaction_id == transaction.id).count() == 0
        draft_row = db.query(ImportDraftRow).filter(ImportDraftRow.draft_id == draft.id).one()
        assert draft_row.duplicate_transaction_id is None
        assert db.query(ImportBatch).filter(ImportBatch.id == batch.id).one_or_none() is not None
        audit = db.query(AuditLog).filter(AuditLog.action == "transaction.deleted").one()
        assert audit.entity_id == str(transaction.id)


def test_import_preview_flags_duplicate_for_explicit_review(api_context, override_user):
    client, sessions = api_context
    with sessions() as db:
        admin = _create_user(db, "admin", "admin")
        workspace = ClientWorkspace(name="Household")
        other_workspace = ClientWorkspace(name="Other household")
        db.add_all([workspace, other_workspace])
        db.flush()
        profile = ParserProfile(
            client_id=workspace.id,
            name="Bank CSV",
            configuration={
                "encoding": "utf-8-sig",
                "delimiter": ",",
                "header_row_number": 1,
                "skip_rows_after_header": 0,
                "date_format": "%Y-%m-%d",
                "decimal_separator": ".",
                "thousands_separator": ",",
                "columns": {
                    "transaction_date": "Date",
                    "description": "Description",
                    "amount": "Amount",
                    "account_name": "Account",
                },
            },
        )
        db.add(profile)
        db.commit()
        db.refresh(workspace)
        db.refresh(profile)
        batch = ImportBatch(
            client_id=workspace.id,
            uploaded_by_user_id=admin.id,
            parser_profile_id=profile.id,
            accepted_count=1,
        )
        db.add(batch)
        db.flush()
        db.add(
            Transaction(
                client_id=workspace.id,
                import_batch_id=batch.id,
                source_row_number=2,
                transaction_date=date(2026, 10, 1),
                description="Coffee Shop",
                amount=Decimal("-4.25"),
                account_name="Checking",
                fingerprint=fingerprint_transaction(
                    date(2026, 10, 1),
                    "Coffee Shop",
                    Decimal("-4.25"),
                    "Checking",
                ),
            )
        )
        db.commit()

    override_user(admin)
    csv_bytes = (
        b"Date,Description,Amount,Account\n"
        b"2026-10-01,Coffee Shop,-4.25,Checking\n"
        b"2026-10-02,Bookstore,-12.00,Checking\n"
    )
    wrong_workspace_profile = client.post(
        f"/api/clients/{other_workspace.id}/imports/preview",
        data={"parser_profile_id": str(profile.id)},
        files={"file": ("transactions.csv", csv_bytes, "text/csv")},
    )
    assert wrong_workspace_profile.status_code == 404

    preview = client.post(
        f"/api/clients/{workspace.id}/imports/preview",
        data={"parser_profile_id": str(profile.id)},
        files={"file": ("transactions.csv", csv_bytes, "text/csv")},
    )

    assert preview.status_code == 201
    preview_data = preview.json()
    assert preview_data["valid_rows"] == 2
    assert preview_data["likely_duplicates"] == 1
    assert preview_data["rows"][0]["likely_duplicate"] is True

    committed = client.post(
        f"/api/imports/{preview_data['draft_id']}/commit",
        json={"include_duplicate_row_ids": []},
    )
    assert committed.status_code == 200
    assert committed.json()["imported_count"] == 1
    assert committed.json()["skipped_duplicate_count"] == 1


def test_category_must_belong_to_transaction_workspace(api_context, override_user):
    client, sessions = api_context
    with sessions() as db:
        user = _create_user(db, "client", "member")
        first = ClientWorkspace(name="First")
        second = ClientWorkspace(name="Second")
        db.add_all([first, second])
        db.flush()
        profile = ParserProfile(
            client_id=first.id,
            name="Profile",
            configuration={
                "columns": {},
            },
        )
        db.add(profile)
        db.commit()
        db.refresh(first)
        db.refresh(second)
        db.refresh(profile)
        db.add(ClientMembership(user_id=user.id, workspace_id=first.id))
        first_category = Category(client_id=first.id, name="Food")
        other_category = Category(client_id=second.id, name="Travel")
        db.add_all([first_category, other_category])
        db.commit()
        db.refresh(first_category)
        db.refresh(other_category)
        batch = ImportBatch(
            client_id=first.id,
            uploaded_by_user_id=user.id,
            parser_profile_id=profile.id,
            accepted_count=1,
        )
        db.add(batch)
        db.flush()
        transaction = Transaction(
            client_id=first.id,
            import_batch_id=batch.id,
            source_row_number=2,
            transaction_date=date(2026, 10, 1),
            description="Coffee",
            amount=Decimal("-4.25"),
            fingerprint="b" * 64,
        )
        db.add(transaction)
        db.commit()
        db.refresh(transaction)

    override_user(user)
    response = client.patch(
        f"/api/transactions/{transaction.id}/category",
        json={"category_id": other_category.id},
    )

    assert response.status_code == 422


def test_workspace_member_can_manage_workspace_categories(api_context, override_user):
    client, sessions = api_context
    with sessions() as db:
        user = _create_user(db, "client", "category-settings")
        workspace = ClientWorkspace(name="Category settings")
        db.add(workspace)
        db.commit()
        db.refresh(workspace)
        db.add(ClientMembership(user_id=user.id, workspace_id=workspace.id))
        db.add_all(
            [
                Category(client_id=workspace.id, name="Food"),
                Category(client_id=workspace.id, name="Travel"),
            ]
        )
        db.commit()

    override_user(user)
    created = client.post(
        f"/api/clients/{workspace.id}/categories",
        json={"name": "Health"},
    )
    assert created.status_code == 201
    category_id = created.json()["id"]

    updated = client.patch(
        f"/api/clients/{workspace.id}/categories/{category_id}",
        json={"name": "Medical"},
    )
    duplicate = client.patch(
        f"/api/clients/{workspace.id}/categories/{category_id}",
        json={"name": "Food"},
    )
    deleted = client.delete(f"/api/clients/{workspace.id}/categories/{category_id}")
    category_list = client.get(f"/api/clients/{workspace.id}/categories")

    assert updated.status_code == 200
    assert updated.json()["name"] == "Medical"
    assert duplicate.status_code == 409
    assert deleted.status_code == 204
    assert {item["name"] for item in category_list.json()} == {"Food", "Travel"}


def test_workspace_category_cannot_be_deleted_after_use(api_context, override_user):
    client, sessions = api_context
    with sessions() as db:
        user = _create_user(db, "client", "category-used")
        workspace = ClientWorkspace(name="Used category")
        db.add(workspace)
        db.commit()
        db.refresh(workspace)
        profile = ParserProfile(
            client_id=workspace.id,
            name="Category profile",
            configuration={"columns": {}},
        )
        db.add(profile)
        db.commit()
        db.refresh(profile)
        db.add(ClientMembership(user_id=user.id, workspace_id=workspace.id))
        category = Category(client_id=workspace.id, name="Food")
        db.add(category)
        db.flush()
        batch = ImportBatch(
            client_id=workspace.id,
            uploaded_by_user_id=user.id,
            parser_profile_id=profile.id,
            accepted_count=1,
        )
        db.add(batch)
        db.flush()
        db.add(
            Transaction(
                client_id=workspace.id,
                import_batch_id=batch.id,
                source_row_number=2,
                transaction_date=date(2026, 10, 1),
                description="Coffee",
                amount=Decimal("-4.25"),
                fingerprint="f" * 64,
                category_id=category.id,
            )
        )
        db.commit()
        db.refresh(category)

    override_user(user)
    response = client.delete(f"/api/clients/{workspace.id}/categories/{category.id}")

    assert response.status_code == 409
    assert "transaction history" in response.json()["detail"]


def test_transaction_filters_sorting_and_workspace_progress(api_context, override_user):
    client, sessions = api_context
    with sessions() as db:
        user = _create_user(db, "client", "filters")
        workspace = ClientWorkspace(name="Filters")
        db.add(workspace)
        db.commit()
        db.refresh(workspace)
        profile = ParserProfile(client_id=workspace.id, name="Profile", configuration={"columns": {}})
        db.add(profile)
        db.commit()
        db.refresh(profile)
        db.add(ClientMembership(user_id=user.id, workspace_id=workspace.id))
        category = Category(client_id=workspace.id, name="Food")
        db.add(category)
        batch = ImportBatch(
            client_id=workspace.id,
            uploaded_by_user_id=user.id,
            parser_profile_id=profile.id,
            accepted_count=2,
        )
        db.add(batch)
        db.flush()
        transactions = [
            Transaction(
                client_id=workspace.id,
                import_batch_id=batch.id,
                source_row_number=2,
                transaction_date=date(2026, 10, 1),
                description="Coffee",
                amount=Decimal("-4.25"),
                account_name="Checking",
                category_id=category.id,
                fingerprint="c" * 64,
            ),
            Transaction(
                client_id=workspace.id,
                import_batch_id=batch.id,
                source_row_number=3,
                transaction_date=date(2026, 10, 3),
                description="Bookstore",
                amount=Decimal("-12.00"),
                account_name="Savings",
                fingerprint="d" * 64,
            ),
        ]
        db.add_all(transactions)
        db.commit()

    override_user(user)
    progress = client.get(f"/api/clients/{workspace.id}/transactions/progress")
    accounts = client.get(f"/api/clients/{workspace.id}/transactions/accounts")
    filtered = client.get(
        f"/api/clients/{workspace.id}/transactions",
        params={
            "status": "categorized",
            "category_id": category.id,
            "account_name": "Checking",
            "date_from": "2026-10-01",
            "date_to": "2026-10-02",
            "sort_by": "amount",
            "sort_order": "asc",
        },
    )
    invalid_range = client.get(
        f"/api/clients/{workspace.id}/transactions",
        params={"date_from": "2026-10-03", "date_to": "2026-10-01"},
    )

    assert progress.status_code == 200
    assert progress.json() == {"total": 2, "categorized": 1, "remaining": 1}
    assert accounts.json() == ["Checking", "Savings"]
    assert filtered.status_code == 200
    assert [item["description"] for item in filtered.json()["items"]] == ["Coffee"]
    assert invalid_range.status_code == 422


def test_admin_can_edit_and_delete_unused_parser_profile(api_context, override_user):
    client, sessions = api_context
    with sessions() as db:
        admin = _create_user(db, "admin", "profile-admin")
        workspace = ClientWorkspace(name="Profile admin")
        db.add(workspace)
        db.commit()
        db.refresh(workspace)
        profile = ParserProfile(
            client_id=workspace.id,
            name="Old profile",
            configuration={
                "columns": {
                    "transaction_date": "Date",
                    "description": "Description",
                    "amount": "Amount",
                },
            },
        )
        db.add(profile)
        db.commit()
        db.refresh(profile)

    override_user(admin)
    updated = client.patch(
        f"/api/admin/parser-profiles/{profile.id}",
        json={
            "name": "Updated profile",
            "configuration": {
                "delimiter": ",",
                "encoding": "utf-8-sig",
                "header_row_number": 0,
                "skip_rows_after_header": 0,
                "date_format": "%Y-%m-%d",
                "decimal_separator": ".",
                "thousands_separator": None,
                "columns": {
                    "transaction_date": "0",
                    "description": "1",
                    "debit": "2",
                    "credit": "3",
                },
            },
        },
    )
    deleted = client.delete(f"/api/admin/parser-profiles/{profile.id}")

    assert updated.status_code == 200
    assert updated.json()["name"] == "Updated profile"
    assert updated.json()["configuration"]["header_row_number"] == 0
    assert deleted.status_code == 204
    with sessions() as db:
        assert db.query(ParserProfile).filter(ParserProfile.id == profile.id).one_or_none() is None


def test_parser_profile_delete_is_blocked_when_used_by_import_history(api_context, override_user):
    client, sessions = api_context
    with sessions() as db:
        admin = _create_user(db, "admin", "profile-history-admin")
        workspace = ClientWorkspace(name="Profile history")
        db.add(workspace)
        db.commit()
        db.refresh(workspace)
        profile = ParserProfile(
            client_id=workspace.id,
            name="Used profile",
            configuration={"columns": {}},
        )
        db.add(profile)
        db.commit()
        db.refresh(profile)
        batch = ImportBatch(
            client_id=workspace.id,
            uploaded_by_user_id=admin.id,
            parser_profile_id=profile.id,
            accepted_count=0,
        )
        db.add(batch)
        db.commit()

    override_user(admin)
    response = client.delete(f"/api/admin/parser-profiles/{profile.id}")

    assert response.status_code == 409
    assert "Disable it instead" in response.json()["detail"]


def test_admin_can_copy_parser_profile_between_workspaces(api_context, override_user):
    client, sessions = api_context
    with sessions() as db:
        admin = _create_user(db, "admin", "profile-copy-admin")
        source_workspace = ClientWorkspace(name="Profile source")
        target_workspace = ClientWorkspace(name="Profile target")
        db.add_all([source_workspace, target_workspace])
        db.commit()
        db.refresh(source_workspace)
        db.refresh(target_workspace)
        source = ParserProfile(
            client_id=source_workspace.id,
            name="TD chequing",
            configuration={
                "columns": {
                    "transaction_date": "Date",
                    "description": "Description",
                    "amount": "Amount",
                }
            },
        )
        db.add(source)
        db.commit()
        db.refresh(source)

    override_user(admin)
    copied = client.post(
        f"/api/admin/parser-profiles/{source.id}/copy",
        json={"client_id": target_workspace.id},
    )
    source_profiles = client.get(f"/api/admin/parser-profiles?client_id={source_workspace.id}")
    target_profiles = client.get(f"/api/admin/parser-profiles?client_id={target_workspace.id}")

    assert copied.status_code == 201
    assert copied.json()["client_id"] == target_workspace.id
    assert copied.json()["name"] == source.name
    assert source_profiles.status_code == 200
    assert [profile["name"] for profile in source_profiles.json()] == ["TD chequing"]
    assert target_profiles.status_code == 200
    assert [profile["name"] for profile in target_profiles.json()] == ["TD chequing"]

    duplicate = client.post(
        f"/api/admin/parser-profiles/{source.id}/copy",
        json={"client_id": target_workspace.id},
    )
    assert duplicate.status_code == 409


def test_workspace_member_can_update_tax_included_flag(api_context, override_user):
    client, sessions = api_context
    with sessions() as db:
        user = _create_user(db, "client", "tax-flag")
        workspace = ClientWorkspace(name="Tax flag")
        db.add(workspace)
        db.commit()
        db.refresh(workspace)
        profile = ParserProfile(client_id=workspace.id, name="Tax profile", configuration={"columns": {}})
        db.add(profile)
        db.commit()
        db.refresh(profile)
        db.add(ClientMembership(user_id=user.id, workspace_id=workspace.id))
        batch = ImportBatch(
            client_id=workspace.id,
            uploaded_by_user_id=user.id,
            parser_profile_id=profile.id,
            accepted_count=1,
        )
        db.add(batch)
        db.flush()
        transaction = Transaction(
            client_id=workspace.id,
            import_batch_id=batch.id,
            source_row_number=2,
            transaction_date=date(2026, 10, 1),
            description="Taxable purchase",
            amount=Decimal("-10.00"),
            tax_included=False,
            fingerprint="e" * 64,
        )
        db.add(transaction)
        db.commit()
        db.refresh(transaction)

    override_user(user)
    response = client.patch(
        f"/api/transactions/{transaction.id}/tax-included",
        json={"tax_included": True},
    )

    assert response.status_code == 200
    assert response.json()["tax_included"] is True
    with sessions() as db:
        assert db.query(AuditLog).filter(AuditLog.action == "transaction.tax_included_changed").count() == 1


def test_client_invitation_redirects_to_portal_home(api_context, override_user, monkeypatch):
    client, sessions = api_context
    with sessions() as db:
        admin = _create_user(db, "admin", "invite-admin")
        workspace = ClientWorkspace(name="Invitation workspace")
        db.add(workspace)
        db.commit()
        db.refresh(workspace)

    captured_request = {}
    clerk_response = Mock()
    clerk_response.json.return_value = {"id": "invitation-123"}

    def create_invitation(url, *, headers, json, timeout):
        captured_request["url"] = url
        captured_request["json"] = json
        return clerk_response

    monkeypatch.setattr(settings, "clerk_secret_key", "test-secret")
    monkeypatch.setattr(settings, "frontend_origin", "https://portal.example/")
    monkeypatch.setattr(clients_route.httpx, "post", create_invitation)
    override_user(admin)

    response = client.post(
        f"/api/clients/{workspace.id}/invitations",
        json={"email": "client@example.test"},
    )

    assert response.status_code == 201
    assert captured_request["json"]["redirect_url"] == "https://portal.example/"


def test_invitation_provisioning_deduplicates_workspace_memberships(api_context, monkeypatch):
    _, sessions = api_context
    with sessions() as db:
        admin = _create_user(db, "admin", "invite-provisioning-admin")
        first_workspace = ClientWorkspace(name="First invited workspace")
        second_workspace = ClientWorkspace(name="Second invited workspace")
        db.add_all([first_workspace, second_workspace])
        db.commit()
        db.refresh(first_workspace)
        db.refresh(second_workspace)
        expires_at = datetime.now(timezone.utc) + timedelta(days=7)
        db.add_all(
            [
                ClientInvitation(
                    external_invitation_id=f"invite-{index}",
                    email="client@example.test",
                    client_id=client_id,
                    invited_by_user_id=admin.id,
                    expires_at=expires_at,
                )
                for index, client_id in enumerate(
                    [first_workspace.id, second_workspace.id, second_workspace.id],
                    start=1,
                )
            ]
        )
        db.commit()

    clerk_response = Mock()
    clerk_response.json.return_value = {
        "email_addresses": [
            {"id": "email-1", "email_address": "client@example.test"},
        ],
        "primary_email_address_id": "email-1",
    }
    monkeypatch.setattr(settings, "clerk_secret_key", "test-secret")
    monkeypatch.setattr(auth_deps.httpx, "get", lambda *args, **kwargs: clerk_response)

    with sessions() as db:
        user = auth_deps._provision_from_accepted_invitation("clerk-subject-client", db)
        memberships = (
            db.query(ClientMembership.workspace_id)
            .filter(ClientMembership.user_id == user.id)
            .order_by(ClientMembership.workspace_id)
            .all()
        )
        accepted_invitations = db.query(ClientInvitation).filter(ClientInvitation.accepted_at.is_not(None)).count()

    assert memberships == [(first_workspace.id,), (second_workspace.id,)]
    assert accepted_invitations == 3


def test_admin_workspace_access_overview_groups_invites_and_shows_members(api_context, override_user):
    client, sessions = api_context
    with sessions() as db:
        admin = _create_user(db, "admin", "access-overview-admin")
        member = _create_user(db, "client", "access-overview-member")
        active_workspace = ClientWorkspace(name="Active workspace")
        pending_workspace = ClientWorkspace(name="Pending workspace")
        db.add_all([active_workspace, pending_workspace])
        db.commit()
        db.refresh(active_workspace)
        db.refresh(pending_workspace)
        membership = ClientMembership(user_id=member.id, workspace_id=active_workspace.id)
        db.add(membership)
        db.flush()
        accepted_at = datetime.now(timezone.utc)
        db.add(
            ClientInvitation(
                external_invitation_id="accepted-access-invite",
                email=member.email,
                client_id=active_workspace.id,
                invited_by_user_id=admin.id,
                expires_at=accepted_at + timedelta(days=7),
                accepted_at=accepted_at,
            )
        )
        expires_at = accepted_at + timedelta(days=7)
        db.add_all(
            [
                ClientInvitation(
                    external_invitation_id=f"pending-access-invite-{index}",
                    email="pending@example.test",
                    client_id=pending_workspace.id,
                    invited_by_user_id=admin.id,
                    expires_at=expires_at,
                )
                for index in range(2)
            ]
        )
        db.commit()

    override_user(admin)
    response = client.get("/api/admin/workspace-access")

    assert response.status_code == 200
    rows = response.json()
    assert len(rows) == 2
    active_row = next(row for row in rows if row["workspace_name"] == "Active workspace")
    pending_row = next(row for row in rows if row["workspace_name"] == "Pending workspace")
    assert active_row["email"] == member.email
    assert active_row["status"] == "active"
    assert active_row["accepted_at"] is not None
    assert pending_row["email"] == "pending@example.test"
    assert pending_row["status"] == "pending"

    override_user(member)
    forbidden = client.get("/api/admin/workspace-access")
    assert forbidden.status_code == 403


def test_invitation_error_reports_clerk_status_and_code(api_context, override_user, monkeypatch):
    client, sessions = api_context
    with sessions() as db:
        admin = _create_user(db, "admin", "invite-error-admin")
        workspace = ClientWorkspace(name="Invite error workspace")
        db.add(workspace)
        db.commit()
        db.refresh(workspace)

    request = httpx.Request("POST", "https://api.clerk.com/v1/invitations")
    clerk_response = httpx.Response(
        422,
        json={"errors": [{"code": "form_identifier_exists"}]},
        request=request,
    )
    monkeypatch.setattr(settings, "clerk_secret_key", "test-secret")
    monkeypatch.setattr(clients_route.httpx, "post", lambda *args, **kwargs: clerk_response)
    override_user(admin)

    response = client.post(
        f"/api/clients/{workspace.id}/invitations",
        json={"email": "existing@example.test"},
    )

    assert response.status_code == 502
    assert "HTTP 422" in response.json()["detail"]
    assert "form_identifier_exists" in response.json()["detail"]
