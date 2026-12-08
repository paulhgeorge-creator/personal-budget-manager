# Design rationale

## Release 2 (pandas)

### One cleaning decision. Duplicate ids keep the first row and exclude the later ones

When the same id appears twice, the program cannot know which row is right. I did not want to guess, so the rule is simple and visible. The first row with that id is kept, every later row with the same id is excluded from the analysis, and the check reports both row numbers (for example `Row 4 (T002): duplicate id 'T002' (first used on row 3); this later row is excluded`). I considered dropping all copies, but that would throw away a row that may be correct. I also considered keeping the last copy, but then the same file would give a different result if someone appended a row. Keeping the first is stable, easy to explain, and nothing is deleted from the original file. The user fixes the file and runs the command again. The same idea applies to every other bad value. A row with a bad date, amount, kind, category or currency is excluded and explained, and no value is corrected silently (`eur` stays invalid, `12.345` is not rounded).

### One architectural choice. Validation reuses the Release 1 rules, and pandas is used only for analysis

The cell rules (id, date, kind, category, amount, currency) stay in `validation.py`, the single place that already had them. The new `data_quality.py` reads the CSV as text with pandas (`dtype=str`, so pandas cannot quietly turn a bad date into NaT or an amount into a float) and sends every row through those same functions. Rows that pass go into a clean DataFrame. Rows that fail go into an issues table. Then `analysis.py` only ever sees the clean DataFrame, and `reports.py` only prints and exports results. This gives a clear split.

* `data_quality.py` answers which rows can be trusted.
* `analysis.py` answers what the trusted rows say. Each function takes a DataFrame and returns a new one, so it is easy to test with small inputs.
* `reports.py` and `cli.py` handle output and commands.

The benefit is that a row is valid in Release 1 and in Release 2 for the same reasons, with the same messages, and the analysis code never has to think about bad data. The cost is that validation loops over the rows one by one instead of using fast vectorised checks. For a personal budget file that is fine, and it keeps the error messages exactly the same as in Release 1.

## Release 1 design (still true)

I kept a strict split between three layers so each part can be tested on its own. `cli.py` only parses arguments and prints output. `services.py` owns the budget rules (id assignment, totals, and undo). `storage.py` only reads and writes CSV. All checks run in `validation.py` at the two entry points that accept external data, a new `add` from the CLI and a row imported from a file. After every successful change, including undo, the service writes the full file through a temporary file that is then renamed, so the copy on disk is the current true state.

One difference between the releases is on purpose. Release 1 `load` is all or nothing, because it replaces the working file. Release 2 `analyze` and `export` only read the file, so they analyse the valid rows and list the invalid ones, which is more useful when you just want to see your numbers.
