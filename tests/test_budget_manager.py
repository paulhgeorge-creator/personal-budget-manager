"""Tests for the budget manager.

One normal case and several boundary cases, each with an explicit
expected result. Tests use a temporary CSV file so they never touch
the sample data or a real budget file.
"""

import tempfile
import unittest
from pathlib import Path
import sys

# Make the package importable when tests are run from the project folder
# with PYTHONPATH=src, and also when they are launched without that hint.
SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from budget_manager.services import BudgetService
from budget_manager.storage import load_transactions
from budget_manager.validation import ValidationError


class BudgetManagerTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.path = Path(self.folder.name) / "transactions.csv"
        self.service = BudgetService(self.path)

    def tearDown(self):
        self.folder.cleanup()

    def test_add_and_report_normal_case(self):
        """A valid income and a valid expense produce the expected balance."""
        income = self.service.add_transaction(
            amount="2000.00",
            category="salary",
            kind="income",
            date="2026-09-05",
            currency="EUR",
        )
        expense = self.service.add_transaction(
            amount="18.50",
            category="food",
            kind="expense",
            date="2026-09-04",
            currency="EUR",
        )

        self.assertEqual(income.id, "T001")
        self.assertEqual(expense.id, "T002")
        self.assertEqual(len(self.service.list_transactions()), 2)

        summary = self.service.report()
        self.assertEqual(summary["count"], 2)
        self.assertEqual(summary["by_kind"]["income"]["EUR"], 2000.00)
        self.assertEqual(summary["by_kind"]["expense"]["EUR"], 18.50)
        self.assertEqual(summary["by_category"]["salary"]["EUR"], 2000.00)
        self.assertEqual(summary["by_category"]["food"]["EUR"], -18.50)
        self.assertEqual(summary["balance"]["EUR"], 1981.50)

        # The file on disk must contain the same two rows after add.
        reloaded = load_transactions(self.path)
        self.assertEqual([item.id for item in reloaded], ["T001", "T002"])

    def test_amount_must_be_greater_than_zero(self):
        """Zero and negative amounts are rejected; nothing is saved."""
        with self.assertRaises(ValidationError) as zero_case:
            self.service.add_transaction(
                amount="0",
                category="food",
                kind="expense",
                date="2026-09-04",
                currency="EUR",
            )
        self.assertEqual(zero_case.exception.messages, ["amount must be > 0"])

        with self.assertRaises(ValidationError) as negative_case:
            self.service.add_transaction(
                amount="-5.00",
                category="food",
                kind="expense",
                date="2026-09-04",
                currency="EUR",
            )
        self.assertEqual(negative_case.exception.messages, ["amount must be > 0"])

        self.assertEqual(self.service.list_transactions(), [])
        self.assertFalse(self.path.exists())

    def test_csv_load_reports_row_four_amount_error(self):
        """Invalid CSV rows get locatable messages and are not imported.

        The fixture places a negative amount on file line 4 so the
        message matches the brief: 'Row 4: amount must be > 0'.
        """
        source = Path(self.folder.name) / "incoming.csv"
        source.write_text(
            "id,date,kind,category,amount,currency\n"
            "T001,2026-09-04,expense,food,18.50,EUR\n"
            "T002,2026-09-05,income,salary,2000.00,EUR\n"
            "T003,2026-09-06,expense,food,-5.00,EUR\n",
            encoding="utf-8",
        )

        with self.assertRaises(ValidationError) as error:
            load_transactions(source)

        self.assertIn("Row 4: amount must be > 0", error.exception.messages)
        # An invalid source must not overwrite the working file.
        with self.assertRaises(ValidationError):
            self.service.replace_with_file(source)
        self.assertFalse(self.path.exists())

    def test_undo_is_written_to_disk(self):
        """Undo removes the last row and a later reload sees the same state."""
        self.service.add_transaction(
            amount="18.50",
            category="food",
            kind="expense",
            date="2026-09-04",
            currency="EUR",
        )
        self.service.add_transaction(
            amount="12.00",
            category="transport",
            kind="expense",
            date="2026-09-06",
            currency="EUR",
        )

        removed = self.service.undo_last()
        self.assertEqual(removed.id, "T002")
        self.assertEqual([item.id for item in self.service.list_transactions()], ["T001"])

        # Simulate a crash and reload by building a new service from the file.
        after_reload = BudgetService(self.path)
        self.assertEqual(
            [item.id for item in after_reload.list_transactions()],
            ["T001"],
        )

        with self.assertRaises(ValidationError) as empty_undo:
            BudgetService(Path(self.folder.name) / "empty.csv").undo_last()
        self.assertEqual(empty_undo.exception.messages, ["no transactions to undo"])

    def test_interactive_menu_rejects_bad_input_and_keeps_going(self):
        """The prompt menu shows the error, saves nothing invalid, and continues."""
        import io
        from contextlib import redirect_stdout

        from budget_manager.cli import run_menu

        answers = iter([
            "1", "0", "food", "", "2026-09-04", "",      # rejected: amount 0
            "1", "18.50", "food", "", "2026-09-04", "",  # accepted
            "6",
        ])
        output = io.StringIO()
        with redirect_stdout(output):
            code = run_menu(self.service, read=lambda prompt: next(answers))

        self.assertEqual(code, 0)
        self.assertIn("amount must be > 0", output.getvalue())
        self.assertIn("Added T001 (2026-09-04, expense, food, 18.50 EUR)", output.getvalue())
        self.assertEqual(
            [item.id for item in BudgetService(self.path).list_transactions()],
            ["T001"],
        )

    def test_amount_two_decimal_places_is_saved_exactly(self):
        """12.34 is accepted and written to the file as 12.34, not rounded."""
        item = self.service.add_transaction(
            amount="12.34",
            category="food",
            kind="expense",
            date="2026-09-04",
            currency="EUR",
        )
        self.assertEqual(format(item.amount, "f"), "12.34")
        self.assertEqual(item.to_row()["amount"], "12.34")
        saved = self.path.read_text(encoding="utf-8")
        self.assertIn("T001,2026-09-04,expense,food,12.34,EUR", saved)

    def test_amount_extra_decimal_places_are_rejected(self):
        """12.345 is rejected; the entered value is not rounded on save."""
        with self.assertRaises(ValidationError) as error:
            self.service.add_transaction(
                amount="12.345",
                category="food",
                kind="expense",
                date="2026-09-04",
                currency="EUR",
            )
        self.assertEqual(
            error.exception.messages,
            ["amount must have at most 2 decimal places"],
        )
        self.assertEqual(self.service.list_transactions(), [])
        self.assertFalse(self.path.exists())

    def test_amount_rejects_scientific_notation_text_and_nan(self):
        """1e3, non-numeric text, and NaN are rejected as not a number."""
        for raw in ("1e3", "abc", "nan", "NaN", "inf"):
            with self.subTest(amount=raw):
                with self.assertRaises(ValidationError) as error:
                    self.service.add_transaction(
                        amount=raw,
                        category="food",
                        kind="expense",
                        date="2026-09-04",
                        currency="EUR",
                    )
                self.assertEqual(
                    error.exception.messages,
                    ["amount must be a number"],
                )
        self.assertEqual(self.service.list_transactions(), [])
        self.assertFalse(self.path.exists())

    def test_load_then_save_preserves_original_amounts(self):
        """A valid file's amount text is unchanged after load and save."""
        source = Path(self.folder.name) / "incoming.csv"
        original = (
            "id,date,kind,category,amount,currency\n"
            "T001,2026-09-01,income,salary,2000.00,EUR\n"
            "T002,2026-09-04,expense,food,18.50,EUR\n"
            "T003,2026-09-06,expense,transport,12,EUR\n"
        )
        source.write_text(original, encoding="utf-8")

        loaded = self.service.replace_with_file(source)
        self.assertEqual(
            [format(item.amount, "f") for item in loaded],
            ["2000.00", "18.50", "12"],
        )
        # The working file must round-trip the exact amount strings.
        saved = self.path.read_text(encoding="utf-8")
        self.assertEqual(saved, original)

        # Extra precision in a CSV is rejected and does not change the file.
        bad = Path(self.folder.name) / "too_precise.csv"
        bad.write_text(
            "id,date,kind,category,amount,currency\n"
            "T001,2026-09-04,expense,food,12.345,EUR\n",
            encoding="utf-8",
        )
        with self.assertRaises(ValidationError) as error:
            self.service.replace_with_file(bad)
        self.assertIn(
            "Row 2: amount must have at most 2 decimal places",
            error.exception.messages,
        )
        self.assertEqual(self.path.read_text(encoding="utf-8"), original)


if __name__ == "__main__":
    unittest.main()
