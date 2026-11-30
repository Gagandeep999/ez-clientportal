from datetime import date
from decimal import Decimal

import pytest

from app.importing import fingerprint_transaction, parse_csv
from app.schemas import ParserProfileConfiguration


def test_parser_maps_headers_and_converts_debit_to_negative_amount() -> None:
    csv_content = b"Date,Description,Debit,Credit,Account\n2026-10-01,Coffee,4.25,,Operating\n"
    configuration = {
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
            "debit": "Debit",
            "credit": "Credit",
            "account_name": "Account",
        },
    }

    rows = parse_csv(csv_content, configuration)

    assert len(rows) == 1
    assert rows[0].transaction_date == date(2026, 10, 1)
    assert rows[0].amount == Decimal("-4.25")
    assert rows[0].account_name == "Operating"
    assert rows[0].errors == []


def test_parser_returns_row_level_errors_and_keeps_valid_rows() -> None:
    csv_content = b"Date,Description,Amount\nnot-a-date,Missing date,3.00\n2026-10-02,Valid row,4.00\n"
    configuration = {
        "encoding": "utf-8-sig",
        "delimiter": ",",
        "header_row_number": 1,
        "skip_rows_after_header": 0,
        "date_format": "%Y-%m-%d",
        "decimal_separator": ".",
        "thousands_separator": None,
        "columns": {"transaction_date": "Date", "description": "Description", "amount": "Amount"},
    }

    rows = parse_csv(csv_content, configuration)

    assert rows[0].errors
    assert rows[0].fingerprint is None
    assert rows[1].errors == []
    assert rows[1].fingerprint is not None


def test_fingerprint_ignores_case_and_repeated_whitespace() -> None:
    first = fingerprint_transaction(date(2026, 10, 1), "Coffee  Shop", Decimal("4.20"), "Chequing")
    second = fingerprint_transaction(date(2026, 10, 1), "coffee shop", Decimal("4.20"), "CHEQUING")

    assert first == second


def test_profile_requires_date_description_and_an_amount_source() -> None:
    with pytest.raises(ValueError):
        ParserProfileConfiguration(
            columns={"transaction_date": "Date", "description": "Description"}
        )
