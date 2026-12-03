# AI disclosure

This project was drafted with help from an AI assistant during a Programming with Python practice session. The assistant was used to scaffold the module layout, validation messages, tests, and documentation so the submission could follow the brief (layered design, boundary validation, sample data, and a working CLI).

The generated code was reviewed against the practice brief. The tests and an end-to-end CLI session were run to confirm the required behavior, including rejection of invalid rows with locatable messages and an undo command that updates the file on disk. No suggested "fix" that would silently rewrite bad input (for example, lowercasing `EUR` or skipping broken CSV rows) was kept.

A later revision used an AI assistant to tighten amount handling after review feedback: amounts with more than two decimal places are now rejected instead of being rounded on save, values are stored as `Decimal` rather than `float`, and tests were added for exact save, rejected precision, rejected non-numeric input, and a load-then-save round trip. The change was checked against the existing validation messages and the original tests so that zero and negative amounts still report `amount must be > 0`.
