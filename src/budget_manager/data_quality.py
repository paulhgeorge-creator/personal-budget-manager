"""Load a transaction CSV into pandas and check its quality (Release 2).

This module answers one question: which rows of the file can be trusted?
It never changes the original file. Rows that fail a check are listed in
an "issues" table with the row number and the reason, and they are left
out of the clean table that the analysis uses.

The field rules are not repeated here. Each cell goes through the same
functions as in Release 1 (validation.py), so the app has one set of
rules and one set of error messages.
"""

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from .validation import COLUMNS, ValidationError, validate_fields, validate_id


class DataFileError(Exception):
    """The file itself cannot be used (missing, empty, wrong columns...)."""


@dataclass
class QualityResult:
    """What the quality check found in one file."""

    clean: pd.DataFrame     # valid rows, with a float amount and year_month
    issues: pd.DataFrame    # one line per problem: row, id, problem
    rows_read: int          # data rows in the file (blank lines not counted)
    ignored_columns: list   # extra columns that were present but not used


def read_raw_csv(path):
    """Read the CSV as plain text, check that the six columns exist.

    Everything is read as text (dtype=str) so pandas cannot quietly turn
    "2026-13-40" into NaT or "12.50" into a float before we check it.
    Raises DataFileError with a clear message for a missing file, an
    empty file, a file with no data rows, or missing columns.
    """
    path = Path(path)
    if not path.exists():
        raise DataFileError(
            f"File not found: {path}. Check the path and try again."
        )
    if not path.is_file():
        raise DataFileError(f"{path} is not a file.")

    try:
        raw = pd.read_csv(
            path,
            dtype=str,
            keep_default_na=False,   # keep empty cells as "" and "nan" as text
            skip_blank_lines=False,  # so row numbers match the real line numbers
        )
    except pd.errors.EmptyDataError:
        raise DataFileError(
            f"File is empty: {path} has no header row and no data."
        ) from None
    except pd.errors.ParserError as exc:
        detail = str(exc).replace("Error tokenizing data. C error: ", "").strip()
        raise DataFileError(
            f"Could not read {path} as CSV ({detail}). "
            "Check that every row has the same number of commas as the header."
        ) from None
    except UnicodeDecodeError:
        raise DataFileError(
            f"Could not read {path}: it is not a UTF-8 text file."
        ) from None
    except OSError as exc:
        raise DataFileError(f"Could not open {path}: {exc}") from None

    # If a data row has more values than the header, pandas would quietly use
    # the first column as the index. Treat that as a broken file instead.
    if not isinstance(raw.index, pd.RangeIndex):
        raise DataFileError(
            f"Could not read {path} as CSV: some rows have more values than "
            f"the header ({len(raw.columns)} columns). "
            "Check that every row has the same number of commas as the header."
        )

    raw.columns = [str(name).strip() for name in raw.columns]
    missing = [name for name in COLUMNS if name not in raw.columns]
    if missing:
        raise DataFileError(
            f"Missing required column(s): {', '.join(missing)}. "
            f"Expected columns: {', '.join(COLUMNS)}. "
            f"Found: {', '.join(raw.columns)}."
        )

    raw = raw.fillna("")  # short rows leave trailing cells empty
    # A completely blank line is not a transaction. Dropping it keeps the
    # index (and so the row number) of every other row unchanged.
    blank = (raw[list(COLUMNS)].apply(lambda col: col.str.strip()) == "").all(axis=1)
    raw = raw[~blank]
    if raw.empty:
        raise DataFileError(
            f"No transactions found in {path}: the file has a header but no data rows."
        )
    return raw


def validate_frame(raw):
    """Check every row of the raw table and split it into clean and issues.

    Rules applied to each row (documented in README.md):
      * id, date, kind, category, amount, currency follow validation.py
      * amount must be positive and finite (no nan, inf or 1e3)
      * an id may appear only once: the first row with that id is kept
        and every later row with the same id is excluded and reported
    Nothing is corrected silently: a bad value excludes its row.
    """
    issues = []
    clean_rows = []
    first_seen = {}  # id -> file row number of its first appearance

    for index, row in raw.iterrows():
        row_number = index + 2  # +1 for the header, +1 because index starts at 0
        problems = []

        try:
            fields = validate_fields(row[list(COLUMNS)].to_dict(), require_id=True)
        except ValidationError as exc:
            fields = None
            problems.extend(exc.messages)

        # Duplicate check. Only ids that are well formed can be compared.
        try:
            row_id = validate_id(row["id"])
        except ValidationError:
            row_id = None
        if row_id is not None:
            if row_id in first_seen:
                problems.append(
                    f"duplicate id '{row_id}' (first used on row "
                    f"{first_seen[row_id]}); this later row is excluded"
                )
            else:
                first_seen[row_id] = row_number

        if problems:
            for text in problems:
                issues.append(
                    {"row": row_number, "id": row["id"].strip(), "problem": text}
                )
        else:
            clean_rows.append(fields)

    issues_table = pd.DataFrame(issues, columns=["row", "id", "problem"])

    clean = pd.DataFrame(clean_rows, columns=list(COLUMNS))
    if not clean.empty:
        clean["amount"] = clean["amount"].astype(float)
        # Derived column: "2026-09-04" -> "2026-09". Used for the monthly summary.
        clean["year_month"] = pd.to_datetime(clean["date"]).dt.strftime("%Y-%m")
    else:
        clean["amount"] = clean["amount"].astype(float)
        clean["year_month"] = pd.Series(dtype=str)

    return clean, issues_table


def check_file(path):
    """Read a CSV and return a QualityResult. Raises DataFileError."""
    raw = read_raw_csv(path)
    clean, issues = validate_frame(raw)
    ignored = [name for name in raw.columns if name not in COLUMNS]
    return QualityResult(clean, issues, len(raw), ignored)


def summarise_quality(result):
    """Return the lines that explain what the check found."""
    valid = len(result.clean)
    invalid_rows = result.issues["row"].nunique() if not result.issues.empty else 0
    duplicates = result.issues["problem"].str.startswith("duplicate id").sum()
    lines = [
        f"Rows read: {result.rows_read}  |  valid: {valid}  |  "
        f"invalid (excluded): {invalid_rows}  |  duplicate ids: {duplicates}"
    ]
    if result.ignored_columns:
        lines.append(
            "Note: extra column(s) ignored: " + ", ".join(result.ignored_columns)
        )
    for item in result.issues.itertuples(index=False):
        label = f" ({item.id})" if item.id else ""
        lines.append(f"  Row {item.row}{label}: {item.problem}")
    if not result.issues.empty:
        lines.append(
            "The original file was not changed. Fix these rows in the file "
            "and run the command again."
        )
    return lines
