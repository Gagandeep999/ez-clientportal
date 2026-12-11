from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator


class UserOut(BaseModel):
    id: int
    email: str
    role: str
    model_config = ConfigDict(from_attributes=True)


class ClientCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)


class ClientInvitationCreate(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    role: Literal["client", "workspace_admin"] = "client"


class ClientInvitationOut(BaseModel):
    id: int
    email: str
    client_id: int
    expires_at: datetime
    model_config = ConfigDict(from_attributes=True)


class WorkspaceInvitationResult(BaseModel):
    status: Literal["invited", "existing_account_added"]
    email: str
    client_id: int
    role: Literal["client", "workspace_admin"]
    expires_at: datetime | None


class WorkspaceMemberOut(BaseModel):
    user_id: int
    email: str
    role: str
    is_global_admin: bool
    access_since: datetime


class WorkspaceMemberRoleUpdate(BaseModel):
    role: Literal["client", "workspace_admin"]


class WorkspaceAccessOut(BaseModel):
    client_id: int
    workspace_name: str
    email: str
    user_id: int | None
    status: Literal["active", "inactive", "pending", "expired", "accepted_without_access"]
    role: str | None
    invited_at: datetime | None
    accepted_at: datetime | None
    expires_at: datetime | None
    access_since: datetime | None


class ClientOut(BaseModel):
    id: int
    name: str
    workspace_code: str
    status: str
    created_at: datetime
    workspace_role: str | None = None
    model_config = ConfigDict(from_attributes=True)


class CategoryOut(BaseModel):
    id: int
    name: str
    model_config = ConfigDict(from_attributes=True)


class CategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class CategoryUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class AutoCategoryRuleCreate(BaseModel):
    pattern: str = Field(min_length=1, max_length=255)
    category_id: int


class AutoCategoryRuleUpdate(AutoCategoryRuleCreate):
    pass


class AutoCategoryRuleOut(BaseModel):
    id: int
    pattern: str
    category_id: int
    category_name: str
    priority: int


class ParserProfileConfiguration(BaseModel):
    delimiter: str = Field(default=",", min_length=1, max_length=1)
    encoding: str = Field(default="utf-8-sig", min_length=1, max_length=40)
    header_row_number: int = Field(default=1, ge=0, le=100)
    skip_rows_after_header: int = Field(default=0, ge=0, le=1000)
    date_format: str = Field(
        default="%Y-%m-%d",
        min_length=1,
        max_length=64,
        description="Preferred Python strptime format; common ISO, US slash, and month-name formats are also detected.",
    )
    decimal_separator: str = Field(default=".", min_length=1, max_length=1)
    thousands_separator: str | None = Field(default=",", max_length=1)
    columns: dict[str, str] = Field(
        description="CSV header names or zero-based column indexes for transaction_date, description, amount/debit/credit, and account_name."
    )

    @model_validator(mode="after")
    def validate_required_columns(self) -> "ParserProfileConfiguration":
        if not self.columns.get("transaction_date") or not self.columns.get("description"):
            raise ValueError("transaction_date and description columns are required")
        if not self.columns.get("amount") and not (
            self.columns.get("debit") or self.columns.get("credit")
        ):
            raise ValueError("Configure amount or at least one of debit/credit")
        if self.columns.get("amount") and (self.columns.get("debit") or self.columns.get("credit")):
            raise ValueError("Configure either amount or debit/credit columns, not both")
        if self.thousands_separator == self.decimal_separator:
            raise ValueError("Decimal and thousands separators must differ")
        return self


class ParserProfileCreate(BaseModel):
    client_id: int
    name: str = Field(min_length=1, max_length=120)
    configuration: ParserProfileConfiguration


class ParserProfileCopy(BaseModel):
    client_id: int


class ParserProfileUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    configuration: ParserProfileConfiguration | None = None
    is_active: bool | None = None


class ParserProfileOut(BaseModel):
    id: int
    client_id: int
    name: str
    configuration: ParserProfileConfiguration
    is_active: bool
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class ImportPreviewRow(BaseModel):
    id: int
    row_number: int
    transaction_date: date | None
    description: str | None
    amount: Decimal | None
    account_name: str | None
    errors: list[str]
    likely_duplicate: bool


class ImportPreviewOut(BaseModel):
    draft_id: int
    total_rows: int
    valid_rows: int
    invalid_rows: int
    likely_duplicates: int
    rows: list[ImportPreviewRow]


class ImportCommitRequest(BaseModel):
    include_duplicate_row_ids: list[int] = Field(default_factory=list)


class ImportCommitOut(BaseModel):
    batch_id: int
    imported_count: int
    skipped_duplicate_count: int


class TransactionNoteCreate(BaseModel):
    body: str = Field(min_length=1, max_length=5000)


class TransactionNoteOut(BaseModel):
    id: int
    transaction_id: int
    author_user_id: int
    body: str
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class TransactionOut(BaseModel):
    id: int
    client_id: int
    transaction_date: date
    description: str
    amount: Decimal
    account_name: str | None
    tax_included: bool
    category_id: int | None
    category_name: str | None = None
    notes: list[TransactionNoteOut] = Field(default_factory=list)


class TransactionPage(BaseModel):
    items: list[TransactionOut]
    total: int
    page: int
    page_size: int


class TransactionProgress(BaseModel):
    total: int
    categorized: int
    remaining: int


class TransactionCategoryUpdate(BaseModel):
    category_id: int | None


class TransactionTaxIncludedUpdate(BaseModel):
    tax_included: bool


class TransactionExportRequest(BaseModel):
    transaction_ids: list[int] = Field(min_length=1, max_length=2000)


