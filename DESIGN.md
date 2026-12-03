# Design rationale

I kept a strict split between three layers so each part can be tested on its own. `cli.py` only parses arguments and prints output. `services.py` owns the budget rules (id assignment, totals, and undo). `storage.py` only reads and writes CSV. All checks run in `validation.py` at the two entry points that accept external data: a new `add` from the CLI, and a row imported from a file. That way both paths use the same rules and the same messages, and no other module tries to "clean up" bad input. After every successful change, including undo, the service writes the full file (via a temporary file that is then renamed) so the copy on disk is the current true state. If the program is closed and opened again, undo still applies to the last row in that file, not to a list that only existed in memory.

## Exit ticket

**What did you verify?**
Loading a CSV whose fourth data line has a negative amount raises `Row 4: amount must be > 0` and does not write any rows to the working file. I also verified that after `undo`, a new `BudgetService` created from the same path loads only the remaining transactions, so undo survives a reload.

**Which boundary changed your design?**
Bad rows mixed into a CSV changed the load policy. I first considered skipping invalid rows and keeping the valid ones, but that would drop data without a complete record of what was ignored. Load is now all-or-nothing: every error is reported, and the working file is left untouched when any row fails. The zero-amount case also confirmed that the message must be `amount must be > 0` for both CLI input and file import, which is why validation sits in one module. Amounts with more than two decimal places were another boundary: writing them with two decimal places on save would change the entered value (for example 12.345 became 12.35). Extra precision is now rejected at the same validation boundary, and accepted amounts are stored as `Decimal` values and written back exactly as entered.

**What would you refactor next?**
In Release 2 I would add a short undo history (not only the last row) stored in the same file or a sidecar, and I would replace ad-hoc `print` calls in the CLI with the `logging` module so a scheduled run can record warnings without mixing them into stdout.
