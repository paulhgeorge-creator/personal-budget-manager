"""Load and save transactions as CSV files.

This module does not calculate balances or prompt the user. It only
reads and writes files, and it sends each imported row through the
shared validation rules.
"""

import csv
from pathlib import Path

from .models import Transaction
from .validation import COLUMNS, ValidationError, validate_fields


def load_transactions(path):
    """Load transactions from a CSV file.

    If the file does not exist yet, return an empty list (a new budget).
    If any row fails validation, raise ValidationError with one message
    per bad row and do not return a partial list. Silent skipping would
    hide bad data.
    """
    path = Path(path)
    if not path.exists():
        return []

    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValidationError("file is empty or has no header row")
        found = tuple(name.strip() for name in reader.fieldnames)
        if found != COLUMNS:
            expected = ", ".join(COLUMNS)
            actual = ", ".join(reader.fieldnames)
            raise ValidationError(
                f"CSV header must be: {expected} (found: {actual})"
            )

        transactions = []
        messages = []
        seen_ids = set()
        # DictReader starts data on the second line of the file.
        for line_number, row in enumerate(reader, start=2):
            # A completely blank line is not a transaction; skip it
            # but keep the line number of later rows accurate.
            if row is None or all((value or "").strip() == "" for value in row.values()):
                continue
            try:
                fields = validate_fields(row, row=line_number, require_id=True)
            except ValidationError as exc:
                messages.extend(exc.messages)
                continue
            if fields["id"] in seen_ids:
                messages.append(
                    f"Row {line_number}: duplicate id '{fields['id']}'"
                )
                continue
            seen_ids.add(fields["id"])
            transactions.append(Transaction(**fields))

    if messages:
        raise ValidationError(messages)
    return transactions


def save_transactions(path, transactions):
    """Write all transactions to a CSV file, replacing previous contents.

    The file is written to a temporary sibling first and then renamed.
    That way a crash mid-write cannot leave a half-finished file as the
    only copy on disk.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(path.name + ".tmp")
    with tmp_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        for item in transactions:
            writer.writerow(item.to_row())
    tmp_path.replace(path)
