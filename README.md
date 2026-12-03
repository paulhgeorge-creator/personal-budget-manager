# Personal Budget Manager (Release 1)

A command-line budget manager for the Programming with Python practice. You can add, list, and report income and expense transactions, save and load them from a CSV file, and undo the last change. Invalid data is rejected with a specific error message. It is never silently corrected.

## Setup

You need Python 3.9 or later. The commands below use `python3`. If your installer provides the name `python` instead, use that. No third-party packages are required to run the app. Tests use the standard-library `unittest` module.

From this folder, add `src` to `PYTHONPATH` so Python can find the package:

```bash
cd budget-manager
export PYTHONPATH=src
```

On Windows (PowerShell):

```powershell
cd budget-manager
$env:PYTHONPATH = "src"
```

On Windows (cmd):

```cmd
cd budget-manager
set PYTHONPATH=src
```

## How to run

### Interactive mode

Run the program with no command (or with `menu`) to get a prompt-driven menu:

```bash
python3 -m budget_manager
```

```
What would you like to do?
  1) Add a transaction
  2) List transactions
  3) Show report
  4) Undo last transaction
  5) Load transactions from a CSV file
  6) Quit
```

Option 1 asks for amount, category, kind (default expense), date (blank for today) and currency (default EUR). An invalid answer prints the validation message, saves nothing, and returns to the menu. Every change is written to the file straight away, so quitting at any point keeps the data.

### Command mode

The same actions are available as single commands, which is useful for scripts. Show them with:

```bash
python3 -m budget_manager --help
```

The working file is `data/transactions.csv` by default. It is created automatically on the first successful `add` or `load`. Pass `--file path/to/file.csv` before the command to use a different file.

| Command | What it does |
| --- | --- |
| `add AMOUNT --category CATEGORY` | Add a transaction and save the file |
| `list` | Print every saved transaction |
| `report` | Print totals by kind and by category |
| `undo` | Remove the last transaction and update the file |
| `load PATH` | Validate a CSV and, if every row is valid, replace the working file |

Optional flags for `add`:

- `--kind expense` or `--kind income` (default: expense)
- `--date YYYY-MM-DD` (default: today)
- `--currency EUR` (default: EUR)

Allowed categories are: food, transport, rent, utilities, salary, entertainment, health, education, shopping, other.

Transaction fields are: `id` (assigned automatically, T001 style), `date` (ISO), `kind` (expense or income), `category`, `amount` (must be greater than 0, with at most two decimal places, saved exactly as entered), and `currency` (3-letter ISO code).

## Example session

```bash
export PYTHONPATH=src

python3 -m budget_manager add 2000 --category salary --kind income --date 2026-09-05
python3 -m budget_manager add 18.50 --category food --date 2026-09-04
python3 -m budget_manager add 12 --category transport --date 2026-09-06
python3 -m budget_manager list
python3 -m budget_manager report
python3 -m budget_manager undo
python3 -m budget_manager list
```

Expected output (amounts shown with two decimal places):

```
Added T001 (2026-09-05, income, salary, 2000.00 EUR)
Added T002 (2026-09-04, expense, food, 18.50 EUR)
Added T003 (2026-09-06, expense, transport, 12.00 EUR)
```

```
ID     Date         Kind       Category            Amount  Currency
-------------------------------------------------------------------
T001   2026-09-05   income     salary             2000.00  EUR
T002   2026-09-04   expense    food                 18.50  EUR
T003   2026-09-06   expense    transport            12.00  EUR
```

```
Transactions: 3

By kind
  income     2000.00 EUR
  expense    30.50 EUR

By category
  food            -18.50 EUR
  salary          2000.00 EUR
  transport       -12.00 EUR

Balance
  1969.50 EUR
```

```
Undone T003 (expense, transport, 12.00 EUR)
```

After undo, `list` shows only T001 and T002, and `data/transactions.csv` matches that list. Opening the program again does not bring T003 back.

Validation errors go to stderr and the process exits with code 2. For example, a zero amount is rejected:

```bash
python3 -m budget_manager add 0 --category food
# amount must be > 0
```

Amounts with more than two decimal places are also rejected, rather than being rounded when the file is saved:

```bash
python3 -m budget_manager add 12.345 --category food
# amount must have at most 2 decimal places
```

`data/sample_valid_transactions.csv` contains only valid rows, so it loads cleanly and gives you data to list and report on:

```bash
python3 -m budget_manager load data/sample_valid_transactions.csv
python3 -m budget_manager report
```

`data/sample_transactions.csv` contains both valid and invalid rows so you can see the messages. Loading it should fail and leave the working file unchanged:

```bash
python3 -m budget_manager load data/sample_transactions.csv
```

Row numbers count the header as row 1, so they match the line number in a spreadsheet or text editor. One of the reported lines is `Row 4: amount must be > 0`. Other rows in that file trigger errors for an invalid date, kind, category, currency, amount of zero, a badly formed id, and an amount with more than two decimal places (`Row 12: amount must have at most 2 decimal places`).

## How to test

From this folder:

```bash
export PYTHONPATH=src
python3 -m unittest discover -s tests -v
```

The tests cover:

1. A normal case: adding income and an expense, then checking the report totals and the saved file.
2. A boundary case: amounts of `0` and `-5.00` are rejected with `amount must be > 0`, and nothing is written.
3. A boundary case: loading a CSV whose fourth row has a negative amount reports `Row 4: amount must be > 0` and does not import any rows.
4. A persistence case: undo updates the file, so a new `BudgetService` loaded from disk no longer contains the removed transaction.
5. The interactive menu: an invalid entry shows its error and saves nothing, the session continues, and a valid entry is saved to disk.
6. An amount of `12.34` is accepted and saved as `12.34`. An amount of `12.345` is rejected with `amount must have at most 2 decimal places`.
7. Values such as `1e3`, `abc`, and `nan` are rejected with `amount must be a number`.
8. Loading a valid CSV and saving it again leaves the amount text unchanged (`2000.00`, `18.50`, and `12` stay as entered).

## Known limitations

- Categories must match the fixed list above. New category names are rejected rather than created on the fly.
- Currency codes are checked for format (three uppercase letters) only, not against a full ISO 4217 table.
- Surrounding spaces are trimmed, but case is not changed. `Food` or `eur` is rejected rather than rewritten.
- Mixed currencies are reported separately. There is no exchange-rate conversion.
- Undo removes only the last transaction. There is no redo and no history beyond that last step.
- The tool is intended for one user. There is no lock file, so two processes writing the same file at the same time could clash.
- Dates are stored as calendar dates. Time of day is not recorded.
