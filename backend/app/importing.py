import csv
import hashlib
import io
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any


@dataclass(frozen=True)
class ParsedRow:
    row_number: int
    transaction_date: date | None
    description: str | None
    amount: Decimal | None
    account_name: str | None
    errors: list[str]
    fingerprint: str | None


def _column_index(reference: str, headers: list[str] | None) -> int:
    if reference.isdigit():
        return int(reference)
    if headers is None:
        raise ValueError(f"Column {reference!r} must be a zero-based index when there is no header row")
    normalized_headers = [header.strip() for header in headers]
    try:
        return normalized_headers.index(reference.strip())
    except ValueError as exc:
        raise ValueError(f"Configured column {reference!r} was not found in the CSV header") from exc


def _cell(row: list[str], reference: str | None, headers: list[str] | None) -> str | None:
    if reference is None:
        return None
    index = _column_index(reference, headers)
    if index >= len(row):
        return None
    value = row[index].strip()
    return value or None


def _parse_amount(raw: str | None, config: dict[str, Any]) -> Decimal:
    if raw is None:
        raise ValueError("Amount is missing")
    normalized = raw.strip().replace(" ", "")
    thousands_separator = config.get("thousands_separator")
    if thousands_separator:
        normalized = normalized.replace(thousands_separator, "")
    decimal_separator = config.get("decimal_separator", ".")
    if decimal_separator != ".":
        normalized = normalized.replace(decimal_separator, ".")
    try:
        return Decimal(normalized).quantize(Decimal("0.01"))
    except InvalidOperation as exc:
        raise ValueError(f"Invalid amount: {raw}") from exc


def _parse_date(raw: str, configured_format: str) -> date:
    supported_formats = (
        configured_format,
        "%Y-%m-%d",
        "%m/%d/%Y",
        "%b %d %Y",
        "%B %d %Y",
        "%b %d, %Y",
        "%b%d%Y",
    )
    for date_format in dict.fromkeys(supported_formats):
        try:
            return datetime.strptime(raw, date_format).date()
        except ValueError:
            continue
    raise ValueError(
        f"Date {raw!r} does not match the configured format or a supported format "
        "(YYYY-MM-DD, M/D/YYYY, Mon D YYYY, or MonDDYYYY)"
    )


def fingerprint_transaction(
    transaction_date: date,
    description: str,
    amount: Decimal,
    account_name: str | None,
) -> str:
    components = (
        transaction_date.isoformat(),
        " ".join(description.casefold().split()),
        format(amount, ".2f"),
        " ".join((account_name or "").casefold().split()),
    )
    return hashlib.sha256("\x1f".join(components).encode("utf-8")).hexdigest()


def parse_csv(content: bytes, configuration: dict[str, Any]) -> list[ParsedRow]:
    encoding = configuration.get("encoding", "utf-8-sig")
    try:
        text = content.decode(encoding)
    except (LookupError, UnicodeDecodeError) as exc:
        raise ValueError(f"Unable to decode CSV using {encoding}") from exc

    try:
        rows = list(csv.reader(io.StringIO(text), delimiter=configuration.get("delimiter", ",")))
    except csv.Error as exc:
        raise ValueError("CSV file could not be parsed") from exc

    header_row_number = configuration.get("header_row_number", 1)
    if header_row_number:
        header_index = header_row_number - 1
        headers = rows[header_index] if header_index < len(rows) else None
        if headers is None:
            raise ValueError("Configured header row is missing from the CSV")
        first_data_index = header_index + 1 + configuration.get("skip_rows_after_header", 0)
    else:
        headers = None
        first_data_index = configuration.get("skip_rows_after_header", 0)

    columns = configuration["columns"]
    parsed: list[ParsedRow] = []
    for row_index in range(first_data_index, len(rows)):
        source_row = rows[row_index]
        if not source_row or not any(cell.strip() for cell in source_row):
            continue

        errors: list[str] = []
        parsed_date = None
        description = None
        amount = None
        account_name = None
        try:
            raw_date = _cell(source_row, columns.get("transaction_date"), headers)
            if not raw_date:
                raise ValueError("Date is missing")
            parsed_date = _parse_date(raw_date, configuration.get("date_format") or "%Y-%m-%d")
        except (ValueError, IndexError) as exc:
            errors.append(str(exc))

        try:
            description = _cell(source_row, columns.get("description"), headers)
            if not description:
                raise ValueError("Description is missing")
        except (ValueError, IndexError) as exc:
            errors.append(str(exc))

        try:
            if columns.get("amount"):
                amount = _parse_amount(_cell(source_row, columns["amount"], headers), configuration)
            else:
                debit_raw = _cell(source_row, columns.get("debit"), headers)
                credit_raw = _cell(source_row, columns.get("credit"), headers)
                debit = _parse_amount(debit_raw, configuration) if debit_raw else Decimal("0")
                credit = _parse_amount(credit_raw, configuration) if credit_raw else Decimal("0")
                amount = (credit - debit).quantize(Decimal("0.01"))
                if debit_raw is None and credit_raw is None:
                    raise ValueError("Debit and credit are missing")
        except (ValueError, IndexError) as exc:
            errors.append(str(exc))

        try:
            account_name = _cell(source_row, columns.get("account_name"), headers)
        except (ValueError, IndexError) as exc:
            errors.append(str(exc))

        fingerprint = None
        if parsed_date is not None and description is not None and amount is not None:
            fingerprint = fingerprint_transaction(parsed_date, description, amount, account_name)
        parsed.append(
            ParsedRow(
                row_number=row_index + 1,
                transaction_date=parsed_date,
                description=description,
                amount=amount,
                account_name=account_name,
                errors=errors,
                fingerprint=fingerprint,
            )
        )
    return parsed
