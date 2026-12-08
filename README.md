# Personal Budget Manager (Release 2, pandas)

Author is Paul George (paulhgeorge@student.ie.edu). This is the Programming with Python Practice 2 submission.

Release 1 was a command-line budget manager that saved transactions to a CSV file. Release 2 keeps all of it and adds a pandas analysis. The new commands read a transaction CSV, check its quality, report income, expenses and balance per currency, and export the monthly summary and the category ranking as CSV files.

Reviewed commit id: `<COMMIT_ID>` (replace this with the output of `git rev-parse HEAD` once the version to be assessed is pushed).

## Setup

You need Python 3.9 or later and pandas. Release 1 needed no packages. Release 2 needs pandas only.

```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .venv\Scripts\Activate.ps1
python3 -m pip install -r requirements.txt
export PYTHONPATH=src
```

On Windows PowerShell use `$env:PYTHONPATH = "src"`. On Windows cmd use `set PYTHONPATH=src`. The commands below use `python3`. If your installer provides the name `python` instead, use that.

## Choice about the data format

Release 1 already stores its transactions in a CSV file (`data/transactions.csv`) with the six columns `id, date, kind, category, amount, currency`. So no JSON adapter and no extra export is needed. Any file saved by the Release 1 `add` command can be analysed directly by the Release 2 commands.

## Commands

All Release 2 commands only read the CSV file. They never change it. If you leave out the file name, they use `--file` (default `data/transactions.csv`).

| Command | What it does |
| --- | --- |
| `check FILE` | Validates every row and lists the invalid and duplicate rows. Exit code 1 if any row is invalid. |
| `analyze FILE` | Prints the quality summary, the overview, the monthly summary and the expense ranking with percentages. |
| `filter FILE --month YYYY-MM --category CATEGORY` | Shows the matching transactions with their overview and expense ranking. Use one or both options. |
| `export FILE --out-dir DIR` | Writes `monthly_summary.csv` and `category_ranking.csv` into DIR (default `exports`). |

Exit codes are 0 for success, 1 when `check` finds invalid rows, and 2 when the file or the request cannot be used (the reason goes to stderr).

### Analysing a supplied file

```bash
python3 -m budget_manager analyze data/practice2_valid.csv
```

Real output (shortened here, run the command to see all of it).

```
File: data/practice2_valid.csv
Rows read: 29  |  valid: 29  |  invalid (excluded): 0  |  duplicate ids: 0

Overview (one line per currency)
currency  transactions  total_income  total_expenses  balance
     EUR            25       6150.00         3445.49  2704.51
     GBP             1        300.00            0.00   300.00
     USD             3        100.00           67.50    32.50

Monthly summary
currency year_month  total_income  total_expenses  balance
     EUR    2026-09       2000.00         1142.64   857.36
     EUR    2026-10       2150.00         1181.55   968.45
     EUR    2026-11       2000.00         1121.30   878.70
     ...

Expense ranking (highest first)
currency      category  total_expenses share_of_expenses_pct
     EUR          rent         2550.00                 74.01
     EUR          food          238.35                  6.92
     ...
     GBP (no expenses)            0.00                   N/A
     USD      shopping            45.00                 66.67
     USD          food            22.50                 33.33
Share = category total / total expenses of the same currency (in the rows analysed) x 100. N/A means that total is zero.
```

### Checking a file with bad data

```bash
python3 -m budget_manager check data/practice2_invalid.csv
```

```
Rows read: 14  |  valid: 3  |  invalid (excluded): 11  |  duplicate ids: 1
  Row 4 (T002): duplicate id 'T002' (first used on row 3); this later row is excluded
  Row 5 (T003): date must be ISO format (YYYY-MM-DD)
  Row 6 (T004): amount must be > 0
  Row 7 (T005): amount must be a number
  ...
The original file was not changed. Fix these rows in the file and run the command again.
```

Row numbers match the line numbers in a text editor (the header is row 1). `analyze` and `export` on the same file still work, using only the valid rows, and they print the same list first.

### Filtering transactions

```bash
python3 -m budget_manager filter data/practice2_valid.csv --month 2026-10 --category food
python3 -m budget_manager filter data/practice2_valid.csv --month 2026-11
python3 -m budget_manager filter data/practice2_valid.csv --category salary
```

The first command prints the two matching rows (T013 and T018), a food total of 82.65 EUR and a 100.00 share, because food is the only category in the filtered rows. The month must look like `2026-09` and the category must be one of the allowed categories. A typo gives an error message and exit code 2. A valid filter with no matches prints `No valid transactions match this filter.`

### Exporting the reports

```bash
python3 -m budget_manager export data/practice2_valid.csv --out-dir exports
```

This writes two files and nothing else.

| File | Columns |
| --- | --- |
| `exports/monthly_summary.csv` | currency, year_month, total_income, total_expenses, balance |
| `exports/category_ranking.csv` | currency, category, total_expenses, share_of_expenses_pct |

Both files already exist in the `exports/` folder as examples. The export refuses to write over the original transaction file, and it never edits it.

### Release 1 commands and menu

`add`, `list`, `report`, `undo`, `load` and the interactive menu (`python3 -m budget_manager`) work exactly as in Release 1. The new analysis is available as the commands above. The menu was not changed.

## Validation rules

These are the Release 1 rules, reused through `validation.py`, so a row is valid in both releases or in neither.

| Field | Rule |
| --- | --- |
| id | `T` followed by at least 3 digits, for example `T001`. Must be unique. |
| date | A real calendar date in `YYYY-MM-DD` format. |
| kind | `expense` or `income`. |
| category | One of food, transport, rent, utilities, salary, entertainment, health, education, shopping, other. |
| amount | A plain decimal number greater than 0 with at most 2 decimal places. `nan`, `inf`, `1e3` and text are rejected. |
| currency | Three uppercase letters, for example `EUR`. |

Other handling rules.

* All six columns must exist. Missing ones are named in the error. Extra columns are ignored and reported in a note.
* Nothing is corrected silently. `eur` is not changed to `EUR`, and `12.345` is not rounded.
* A duplicate id keeps the first row with that id and excludes every later row with that id. Both row numbers are in the message.
* A missing file, an empty file, a header with no rows, and a file with no valid rows each give a clear message and exit code 2.
* Different currencies are never added together. Every total and every percentage is calculated per currency.

## Two things explained in my own words

**One pandas operation.** The monthly summary uses `pivot_table(index=["currency", "year_month"], columns="kind", values="amount", aggfunc="sum", fill_value=0)`. It groups the rows by currency and month, and puts income and expense in separate columns. I expected September EUR to be income 2000.00 and expenses 1142.64 because 850.00 + 18.50 + 12.00 + 25.00 + 42.30 + 61.75 + 79.99 + 33.10 + 20.00 adds up to 1142.64. The `fill_value=0` matters because a month with only expenses (USD in November) would otherwise show a missing value for income instead of 0.00.

**One test.** `test_zero_expenses_shows_na_instead_of_dividing_by_zero` loads a file that has only income. I expected the ranking to have exactly one row, with category `(no expenses)`, total 0.00 and share `N/A`, because the denominator (total expenses) is 0 and dividing by it would be wrong. The test checks all three values.

## Tests

```bash
export PYTHONPATH=src
python3 -m unittest discover -s tests -v
```

There are 21 tests. 9 are from Release 1 (`tests/test_budget_manager.py`) and 12 are new (`tests/test_pandas_analysis.py`). Every new test states its expected numbers, worked out by hand from the CSV text in the docstring.

| Test | Kind | Expected result |
| --- | --- | --- |
| `test_normal_summary_on_valid_sample` | normal summary | EUR income 6150.00, expenses 3445.49, balance 2704.51. USD and GBP stay separate. |
| `test_ranking_is_sorted_and_shares_use_the_same_currency` | normal summary | Rent is 2550.00, which is 74.01% of EUR expenses. Highest first. |
| `test_filter_by_month_and_category` | filter | October food is T013 and T018, total 82.65. |
| `test_filter_rejects_bad_month_and_unknown_category` | filter | `2026-9`, `2026-13` and an unknown category raise an error. |
| `test_zero_expenses_shows_na_instead_of_dividing_by_zero` | boundary | Income-only data shows `N/A`. |
| `test_smallest_amount_is_valid_and_zero_is_not` | boundary | 0.01 is valid, 0 and 0.00 are invalid. |
| `test_month_boundaries_land_in_the_right_month` | boundary | 31 Oct and 1 Nov split into two months. 29 Feb 2028 is accepted. |
| `test_invalid_sample_is_reported_row_by_row` | invalid data | 3 valid rows, 11 problems with exact messages. The file is unchanged. |
| `test_file_level_problems_give_clear_messages` | invalid data | Missing file, empty file, header only and missing column each have their own message. |
| `test_export_then_read_back_matches_the_analysis` | export and read-back | The exported CSVs have the right names, columns and values. The original is byte for byte unchanged. |
| `test_export_refuses_to_overwrite_the_original_file` | export | Nothing is written over the original. |
| `test_cli_analyze_filter_export_and_errors` | command line | Exit codes 0, 1 and 2 and the printed numbers. |

## Interpretation of the sample data

Findings from `data/practice2_valid.csv` (EUR rows only).

1. Rent is the biggest cost by far. It is 2550.00 of 3445.49 total EUR expenses, which is 74.01%. Without rent, everything else together is only 895.49 over three months.
2. The balance was positive every month (857.36 in September, 968.45 in October and 878.70 in November). Over the three months that is 2704.51 saved from 6150.00 of income, which is about 43.98%.

One limitation of the data. The sample is small and made up (29 rows, three months, rent identical each month), so it shows how the program works but says nothing reliable about real spending habits. The USD and GBP rows are only 4 transactions, so their shares (for example USD shopping 66.67%) are based on very few rows.

## Known limitations

* The sample data is synthetic. Percentages on a few rows can look dramatic.
* There is no currency conversion, by design. Each currency has its own line.
* A month with no transactions does not appear in the monthly summary (there are no zero rows for empty months).
* Duplicate ids keep the first row. If the first row is the wrong one, the user has to fix the file by hand, because the program does not guess.
* A row that has more values than the header makes pandas unable to read the file, so the whole file is rejected with a message. A row with fewer values is read and reported as invalid.
* Categories and currency format are the fixed Release 1 rules. New categories are rejected.
* Money is handled as floats inside pandas and rounded to 2 decimals for output. This is fine for these sizes, but a very large file could show tiny rounding differences before rounding.
* The interactive menu does not include the analysis. It is available as commands only.

## Project layout

```
src/budget_manager/
  cli.py            commands and the Release 1 menu (parses arguments and prints)
  data_quality.py   reads the CSV with pandas and checks every row (Release 2)
  analysis.py       pandas summaries, ranking, percentages and filter (Release 2)
  reports.py        text tables and CSV export (Release 2)
  validation.py     field rules shared by both releases
  services.py       Release 1 add, list, report, undo
  storage.py        Release 1 CSV load and save
  models.py         Release 1 Transaction class
data/               sample CSV files
exports/            example exported reports
tests/              automated tests
```
