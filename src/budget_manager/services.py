"""Budget logic: add, list, report, and undo.

The service owns domain rules and keeps the CSV file in sync after every
change. It does not parse command-line arguments or print output.
"""

import datetime
from decimal import Decimal
from pathlib import Path

from .models import Transaction
from .storage import load_transactions, save_transactions
from .validation import ValidationError, validate_fields, validate_id


class BudgetService:
    """In-memory list of transactions backed by one CSV file."""

    def __init__(self, path):
        self.path = Path(path)
        self.transactions = load_transactions(self.path)

    def add_transaction(self, amount, category, kind="expense", date=None, currency="EUR"):
        """Validate a new transaction, append it, and save the file.

        `date` defaults to today when it is omitted. Other fields must
        already be present; they are not guessed.
        """
        if date is None:
            date = datetime.date.today().isoformat()
        fields = validate_fields(
            {
                "date": date,
                "kind": kind,
                "category": category,
                "amount": amount,
                "currency": currency,
            },
            require_id=False,
        )
        fields["id"] = validate_id(self._next_id())
        transaction = Transaction(**fields)
        self.transactions.append(transaction)
        self._save()
        return transaction

    def list_transactions(self):
        """Return a copy of the current transactions, in file order."""
        return list(self.transactions)

    def report(self):
        """Return totals by kind and by category, grouped by currency.

        Expenses are subtracted from the balance; income is added.
        Category totals use the same sign convention so a report can
        show where money went and where it came from.
        """
        by_kind = {}
        by_category = {}
        balance = {}
        for item in self.transactions:
            kind_entry = by_kind.setdefault(item.kind, {})
            kind_entry[item.currency] = (
                kind_entry.get(item.currency, Decimal("0")) + item.amount
            )

            signed = item.signed_amount()
            category_entry = by_category.setdefault(item.category, {})
            category_entry[item.currency] = (
                category_entry.get(item.currency, Decimal("0")) + signed
            )

            balance[item.currency] = (
                balance.get(item.currency, Decimal("0")) + signed
            )
        return {
            "count": len(self.transactions),
            "by_kind": by_kind,
            "by_category": by_category,
            "balance": balance,
        }

    def undo_last(self):
        """Remove the last transaction and write the file immediately.

        Undo is not only an in-memory change. After this method returns,
        a fresh load from disk must show the same list. If the list is
        empty, raise ValidationError so the CLI can report it.
        """
        if not self.transactions:
            raise ValidationError("no transactions to undo")
        removed = self.transactions.pop()
        self._save()
        return removed

    def replace_with_file(self, source_path):
        """Load and validate another CSV, then overwrite the working file.

        If the source has any invalid row, the working file is left
        unchanged.
        """
        loaded = load_transactions(source_path)
        self.transactions = loaded
        self._save()
        return list(self.transactions)

    def _next_id(self):
        """Return the next unused id in T001 format."""
        highest = 0
        for item in self.transactions:
            number = int(item.id[1:])
            if number > highest:
                highest = number
        return f"T{highest + 1:03d}"

    def _save(self):
        save_transactions(self.path, self.transactions)
