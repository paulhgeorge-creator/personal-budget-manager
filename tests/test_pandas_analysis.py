"""Tests for the Release 2 pandas analysis.

Each test states its expected result as plain numbers that were worked out
by hand from the CSV text, not by calling the code under test. Tests that
write files use a temporary folder, so the sample data is never changed.
"""

import io
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import pandas as pd

from budget_manager.analysis import (
    expense_ranking,
    filter_transactions,
    monthly_summary,
    overview,
)
from budget_manager.cli import main
from budget_manager.data_quality import DataFileError, check_file
from budget_manager.reports import export_reports, read_back
from budget_manager.validation import ValidationError

DATA = Path(__file__).resolve().parents[1] / "data"
VALID_SAMPLE = DATA / "practice2_valid.csv"
INVALID_SAMPLE = DATA / "practice2_invalid.csv"

HEADER = "id,date,kind,category,amount,currency\n"


class PandasAnalysisTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.tmp = Path(self.folder.name)

    def tearDown(self):
        self.folder.cleanup()

    def write_csv(self, name, body):
        path = self.tmp / name
        path.write_text(HEADER + body, encoding="utf-8")
        return path

    # 1. Normal summary -------------------------------------------------
    def test_normal_summary_on_valid_sample(self):
        """The 29-row sample gives the totals worked out by hand.

        EUR income  = 3 salaries of 2000 + 150 other      = 6150.00
        EUR expense = 1142.64 (Sep) + 1181.55 (Oct) + 1121.30 (Nov) = 3445.49
        EUR balance = 6150.00 - 3445.49                   = 2704.51
        USD income 100.00, expenses 45.00 + 22.50 = 67.50, balance 32.50
        GBP income 300.00, no expenses.
        """
        result = check_file(VALID_SAMPLE)
        self.assertEqual(result.rows_read, 29)
        self.assertEqual(len(result.clean), 29)
        self.assertTrue(result.issues.empty)

        table = overview(result.clean).set_index("currency")
        self.assertEqual(table.loc["EUR", "transactions"], 25)
        self.assertAlmostEqual(table.loc["EUR", "total_income"], 6150.00, places=2)
        self.assertAlmostEqual(table.loc["EUR", "total_expenses"], 3445.49, places=2)
        self.assertAlmostEqual(table.loc["EUR", "balance"], 2704.51, places=2)
        # Currencies stay apart: USD and GBP are not added into EUR.
        self.assertAlmostEqual(table.loc["USD", "total_expenses"], 67.50, places=2)
        self.assertAlmostEqual(table.loc["USD", "balance"], 32.50, places=2)
        self.assertAlmostEqual(table.loc["GBP", "total_income"], 300.00, places=2)
        self.assertEqual(sorted(table.index), ["EUR", "GBP", "USD"])

        monthly = monthly_summary(result.clean).set_index(["currency", "year_month"])
        self.assertAlmostEqual(monthly.loc[("EUR", "2026-09"), "total_expenses"], 1142.64, places=2)
        self.assertAlmostEqual(monthly.loc[("EUR", "2026-10"), "total_income"], 2150.00, places=2)
        self.assertAlmostEqual(monthly.loc[("EUR", "2026-11"), "balance"], 878.70, places=2)
        self.assertEqual(len(monthly), 6)

    def test_ranking_is_sorted_and_shares_use_the_same_currency(self):
        """EUR rent is 3 x 850 = 2550.00 of 3445.49 total, which is 74.01%."""
        clean = check_file(VALID_SAMPLE).clean
        ranking = expense_ranking(clean)
        eur = ranking[ranking["currency"] == "EUR"].reset_index(drop=True)

        self.assertEqual(eur.loc[0, "category"], "rent")
        self.assertAlmostEqual(eur.loc[0, "total_expenses"], 2550.00, places=2)
        self.assertAlmostEqual(eur.loc[0, "share_of_expenses_pct"], 74.01, places=2)
        # Highest first.
        self.assertEqual(list(eur["total_expenses"]), sorted(eur["total_expenses"], reverse=True))
        # The EUR shares add up to 100 (within rounding of 8 categories).
        self.assertAlmostEqual(eur["share_of_expenses_pct"].astype(float).sum(), 100.0, delta=0.05)
        # USD shopping is 45.00 of 67.50 = 66.67%, using only USD expenses.
        usd = ranking[(ranking["currency"] == "USD") & (ranking["category"] == "shopping")]
        self.assertAlmostEqual(float(usd["share_of_expenses_pct"].iloc[0]), 66.67, places=2)

    # 2. Filter ----------------------------------------------------------
    def test_filter_by_month_and_category(self):
        """October food rows are T013 (55.20) and T018 (27.45) = 82.65 EUR."""
        clean = check_file(VALID_SAMPLE).clean
        chosen = filter_transactions(clean, year_month="2026-10", category="food")
        self.assertEqual(list(chosen["id"]), ["T013", "T018"])
        self.assertAlmostEqual(chosen["amount"].sum(), 82.65, places=2)

        # Month only: October has 9 EUR rows + 2 USD rows = 11 rows.
        self.assertEqual(len(filter_transactions(clean, year_month="2026-10")), 11)
        # Category only: food = 6 EUR rows (T003 T006 T009 T013 T018 T022) + 1 USD row (T028) = 7 rows.
        self.assertEqual(len(filter_transactions(clean, category="food")), 7)
        # A month with no data returns an empty table, not an error.
        self.assertTrue(filter_transactions(clean, year_month="2027-01").empty)

    def test_filter_rejects_bad_month_and_unknown_category(self):
        clean = check_file(VALID_SAMPLE).clean
        for bad_month in ("2026-9", "2026-13", "sept", "2026/09"):
            with self.subTest(month=bad_month):
                with self.assertRaises(ValidationError):
                    filter_transactions(clean, year_month=bad_month)
        with self.assertRaises(ValidationError):
            filter_transactions(clean, category="spaceships")

    # 3. Boundary cases --------------------------------------------------
    def test_zero_expenses_shows_na_instead_of_dividing_by_zero(self):
        """Income only: total expenses are 0, so the share must be N/A."""
        path = self.write_csv(
            "income_only.csv",
            "T001,2026-09-01,income,salary,100.00,EUR\n"
            "T002,2026-09-02,income,other,50.00,EUR\n",
        )
        clean = check_file(path).clean
        ranking = expense_ranking(clean)
        self.assertEqual(len(ranking), 1)
        self.assertEqual(ranking.loc[0, "category"], "(no expenses)")
        self.assertEqual(ranking.loc[0, "total_expenses"], 0.0)
        self.assertEqual(ranking.loc[0, "share_of_expenses_pct"], "N/A")
        self.assertAlmostEqual(overview(clean).loc[0, "balance"], 150.00, places=2)

    def test_smallest_amount_is_valid_and_zero_is_not(self):
        """Boundary of 'positive': 0.01 passes, 0 and 0.00 fail."""
        path = self.write_csv(
            "boundary.csv",
            "T001,2026-09-01,expense,food,0.01,EUR\n"
            "T002,2026-09-02,expense,food,0,EUR\n"
            "T003,2026-09-03,expense,food,0.00,EUR\n",
        )
        result = check_file(path)
        self.assertEqual(list(result.clean["id"]), ["T001"])
        self.assertEqual(list(result.issues["row"]), [3, 4])
        self.assertEqual(set(result.issues["problem"]), {"amount must be > 0"})

    def test_month_boundaries_land_in_the_right_month(self):
        """31 Oct and 1 Nov are different months; 29 Feb 2028 is a real date."""
        path = self.write_csv(
            "months.csv",
            "T001,2026-10-31,expense,food,10.00,EUR\n"
            "T002,2026-11-01,expense,food,20.00,EUR\n"
            "T003,2028-02-29,expense,food,5.00,EUR\n",
        )
        monthly = monthly_summary(check_file(path).clean)
        self.assertEqual(list(monthly["year_month"]), ["2026-10", "2026-11", "2028-02"])
        self.assertEqual(list(monthly["total_expenses"]), [10.00, 20.00, 5.00])

    # 4. Invalid data ----------------------------------------------------
    def test_invalid_sample_is_reported_row_by_row(self):
        """Only T001, T002 (first) and T013 are valid in the invalid sample."""
        before = INVALID_SAMPLE.read_bytes()
        result = check_file(INVALID_SAMPLE)

        self.assertEqual(result.rows_read, 14)
        self.assertEqual(list(result.clean["id"]), ["T001", "T002", "T013"])

        problems = {int(row.row): row.problem for row in result.issues.itertuples()}
        self.assertEqual(sorted(problems), [4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14])
        self.assertIn("duplicate id 'T002' (first used on row 3)", problems[4])
        self.assertEqual(problems[5], "date must be ISO format (YYYY-MM-DD)")
        self.assertEqual(problems[6], "amount must be > 0")
        self.assertEqual(problems[7], "amount must be a number")
        self.assertEqual(problems[8], "kind must be expense or income")
        self.assertIn("unknown category 'spaceships'", problems[9])
        self.assertIn("3-letter ISO code", problems[10])
        self.assertIn("id must look like T001", problems[11])
        self.assertEqual(problems[12], "amount must have at most 2 decimal places")
        self.assertEqual(problems[13], "amount must be a number")  # inf is not finite
        self.assertEqual(problems[14], "amount is required")

        # The duplicate kept is the FIRST one (row 3, 18.50), not the later 10.00.
        kept = result.clean.set_index("id").loc["T002"]
        self.assertAlmostEqual(kept["amount"], 18.50, places=2)
        # The original file is never modified.
        self.assertEqual(INVALID_SAMPLE.read_bytes(), before)

    def test_file_level_problems_give_clear_messages(self):
        with self.assertRaises(DataFileError) as missing:
            check_file(self.tmp / "nope.csv")
        self.assertIn("File not found", str(missing.exception))

        empty = self.tmp / "empty.csv"
        empty.write_text("", encoding="utf-8")
        with self.assertRaises(DataFileError) as empty_error:
            check_file(empty)
        self.assertIn("File is empty", str(empty_error.exception))

        header_only = self.tmp / "header_only.csv"
        header_only.write_text(HEADER, encoding="utf-8")
        with self.assertRaises(DataFileError) as no_rows:
            check_file(header_only)
        self.assertIn("no data rows", str(no_rows.exception))

        no_currency = self.tmp / "no_currency.csv"
        no_currency.write_text(
            "id,date,kind,category,amount\nT001,2026-09-01,income,salary,10\n",
            encoding="utf-8",
        )
        with self.assertRaises(DataFileError) as columns:
            check_file(no_currency)
        self.assertIn("Missing required column(s): currency", str(columns.exception))

    # 5. Export and read-back --------------------------------------------
    def test_export_then_read_back_matches_the_analysis(self):
        """Exported CSVs keep their names, columns and values, and the
        original transaction file is not touched."""
        before = VALID_SAMPLE.read_bytes()
        clean = check_file(VALID_SAMPLE).clean
        monthly_path, ranking_path = export_reports(clean, self.tmp / "out", VALID_SAMPLE)

        self.assertEqual(monthly_path.name, "monthly_summary.csv")
        self.assertEqual(ranking_path.name, "category_ranking.csv")

        monthly = read_back(monthly_path)
        self.assertEqual(
            list(monthly.columns),
            ["currency", "year_month", "total_income", "total_expenses", "balance"],
        )
        self.assertEqual(len(monthly), 6)
        row = monthly[(monthly["currency"] == "EUR") & (monthly["year_month"] == "2026-09")]
        self.assertAlmostEqual(float(row["balance"].iloc[0]), 857.36, places=2)

        ranking = read_back(ranking_path)
        self.assertEqual(
            list(ranking.columns),
            ["currency", "category", "total_expenses", "share_of_expenses_pct"],
        )
        top = ranking.iloc[0]
        self.assertEqual((top["currency"], top["category"]), ("EUR", "rent"))
        self.assertAlmostEqual(float(top["total_expenses"]), 2550.00, places=2)
        # The GBP row (income only) is exported with the text N/A.
        gbp = ranking[ranking["currency"] == "GBP"].iloc[0]
        self.assertEqual(gbp["share_of_expenses_pct"], "N/A")

        self.assertEqual(VALID_SAMPLE.read_bytes(), before)

    def test_export_refuses_to_overwrite_the_original_file(self):
        """If the output would be the original file, nothing is written."""
        folder = self.tmp / "same"
        folder.mkdir()
        original = folder / "monthly_summary.csv"
        original.write_text(HEADER + "T001,2026-09-01,expense,food,1.00,EUR\n", encoding="utf-8")
        before = original.read_bytes()
        clean = check_file(original).clean
        with self.assertRaises(ValueError):
            export_reports(clean, folder, original_file=original)
        self.assertEqual(original.read_bytes(), before)

    # 6. Command line ----------------------------------------------------
    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_cli_analyze_filter_export_and_errors(self):
        code, out, _ = self.run_cli("analyze", str(VALID_SAMPLE))
        self.assertEqual(code, 0)
        self.assertIn("6150.00", out)
        self.assertIn("2704.51", out)
        self.assertIn("N/A", out)

        code, out, _ = self.run_cli("filter", str(VALID_SAMPLE), "--month", "2026-10", "--category", "food")
        self.assertEqual(code, 0)
        self.assertIn("2 transaction(s) match", out)
        self.assertIn("82.65", out)

        out_dir = self.tmp / "exports"
        code, out, _ = self.run_cli("export", str(VALID_SAMPLE), "--out-dir", str(out_dir))
        self.assertEqual(code, 0)
        self.assertTrue((out_dir / "monthly_summary.csv").exists())
        self.assertTrue((out_dir / "category_ranking.csv").exists())

        code, _, err = self.run_cli("analyze", str(self.tmp / "missing.csv"))
        self.assertEqual(code, 2)
        self.assertIn("File not found", err)

        code, out, _ = self.run_cli("check", str(INVALID_SAMPLE))
        self.assertEqual(code, 1)
        self.assertIn("Row 4 (T002): duplicate id", out)
        self.assertIn("Row 5 (T003): date must be ISO format", out)

        # analyze on the invalid sample still works on the 3 valid rows.
        code, out, _ = self.run_cli("analyze", str(INVALID_SAMPLE))
        self.assertEqual(code, 0)
        self.assertIn("valid: 3", out)


if __name__ == "__main__":
    unittest.main()
