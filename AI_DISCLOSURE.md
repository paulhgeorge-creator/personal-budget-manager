# AI disclosure

I used generative AI for this practice, so this file follows the "If you use generative AI" section of the brief.

## 1. Tool and what it generated

I used Grok Bot, an AI assistant. It wrote or modified the following Release 2 work.

* New files `src/budget_manager/data_quality.py`, `analysis.py` and `reports.py` (reading the CSV with pandas, the row checks, the overview, monthly summary, expense ranking with percentages, the filter, and the CSV export).
* Changes to `src/budget_manager/cli.py` (the new `check`, `analyze`, `filter` and `export` commands and `run_pandas_command`).
* `tests/test_pandas_analysis.py` (12 new tests).
* `data/practice2_valid.csv`, `data/practice2_invalid.csv`, the example files in `exports/`, `README.md`, `DESIGN.md` and this file.

The Release 1 code (`validation.py`, `services.py`, `storage.py`, `models.py` and the Release 1 tests) is my earlier work. It was reused as it was. The new code calls its validation functions, so I did not write the field rules a second time.

## 2. Why I used it and what I did myself

I used it to speed up the work and to help me find edge cases. The structure (separate validation, analysis and output layers), the field rules, and the policy of never fixing ambiguous values silently come from my Release 1 design. I made the choices for Release 2 that are explained in `DESIGN.md`, which are to keep the first row of a duplicate id, to calculate everything per currency, and to show N/A when total expenses are zero. I ran the commands in the README and the full test suite, and I read the generated code so that I can explain it (see section 4).

## 3. Two concrete examples of AI output I checked

**Example 1. A wrong expected value in a test.**

* Input. `python3 -m budget_manager filter data/practice2_valid.csv --category food`, and the test `test_filter_by_month_and_category`.
* Expected result. The first version of the test said 8 food rows.
* Actual result. The program returned 7 rows and the test failed (`AssertionError: 7 != 8`).
* Correction. I recounted the CSV by hand. Food rows are T003, T006, T009, T013, T018 and T022 in EUR (6 rows) and T028 in USD (1 row), so 7 is right. The code was correct and the expected number in the test was wrong. I fixed the test and wrote the row ids in the comment so the count can be checked.

**Example 2. A file where one row has too many values.**

* Input. A CSV whose first data row has 7 values but the header has 6 (`T003,2026-09-02,expense,food,5,EUR,extra`).
* Expected result. A clear message and no crash.
* Actual result. The first version crashed with `TypeError: can only concatenate str (not "int") to str`. When a row has more values than the header, pandas quietly uses the first column (the id) as the index, and the row number calculation then failed.
* Correction. `read_raw_csv` now checks that the index is a normal number range. If not, it raises `DataFileError` with the message "some rows have more values than the header (6 columns)". I re-ran the command and got that message with exit code 2.

**Example 3 (extra). Number format in the exported CSV.**

* Input. `export data/practice2_valid.csv --out-dir exports`.
* Expected result. Money shown with two decimals, for example `2550.00` and `3.50`.
* Actual result. The first export wrote `2550.0` and `3.5`.
* Correction. I added `float_format="%.2f"` and formatted the share column (which can also hold the text `N/A`) with two decimals. I read the files back in a test to check the values.

## 4. My explanation of how it works

**Monthly grouping.** After validation, a derived column `year_month` is made from the date (`2026-09-04` becomes `2026-09`). The monthly summary groups the valid rows by currency and `year_month`, sums the amounts for income and expense separately, and the balance is income minus expenses. Because currency is part of the grouping, EUR and USD are never added together.

**Category percentage.** I keep only the expense rows, sum them by currency and category, and sort from highest to lowest. For each row, the share is the category total divided by the total expenses of the same currency, times 100. That total is the denominator, and it is stated in the output. If a currency has no expenses, the denominator is zero, so the program shows `N/A` and does not divide. When a filter is used, the denominator is the expenses inside the filtered rows.

**Invalid-row handling.** The file is read as text. Each row goes through the same field checks as Release 1. A row with any problem is put in an issues list with its file row number and the reason, and it is left out of the analysis. For duplicate ids, the first row is kept and later rows are excluded and reported. Nothing is changed or deleted in the original CSV, and no value is fixed by guessing.
