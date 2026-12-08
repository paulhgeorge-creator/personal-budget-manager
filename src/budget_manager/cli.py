"""Command-line interface for the budget manager.

This module only parses arguments and prints results. Budget rules live
in services.py, and file I/O lives in storage.py.

Run from the project folder:

    PYTHONPATH=src python -m budget_manager --help
    PYTHONPATH=src python -m budget_manager add 18.50 --category food
"""

import argparse
import sys

from .analysis import (
    expense_ranking,
    filter_transactions,
    monthly_summary,
    overview,
)
from .data_quality import DataFileError, check_file, summarise_quality
from .reports import DENOMINATOR_NOTE, export_reports, table_text
from .services import BudgetService
from .validation import ValidationError


def build_parser():
    """Create the argparse parser with add, list, report, undo, and load."""
    parser = argparse.ArgumentParser(
        prog="python3 -m budget_manager",
        description="Personal budget manager (Release 2: pandas analysis)."
    )
    parser.add_argument(
        "--file",
        default="data/transactions.csv",
        help="CSV file used to save and load transactions "
        "(default: data/transactions.csv)",
    )
    commands = parser.add_subparsers(dest="command")

    commands.add_parser(
        "menu",
        help="Start the interactive menu (same as running with no command)",
    )

    add = commands.add_parser("add", help="Add a transaction and save it")
    add.add_argument("amount", help="Positive amount, for example 18.50")
    add.add_argument(
        "--category",
        required=True,
        help="One of the allowed categories, for example food",
    )
    add.add_argument(
        "--kind",
        default="expense",
        help="expense or income (default: expense)",
    )
    add.add_argument(
        "--date",
        default=None,
        help="ISO date YYYY-MM-DD (default: today)",
    )
    add.add_argument(
        "--currency",
        default="EUR",
        help="ISO currency code (default: EUR)",
    )

    commands.add_parser("list", help="List all saved transactions")
    commands.add_parser("report", help="Show totals by kind and category")
    commands.add_parser(
        "undo",
        help="Remove the last transaction and update the file",
    )

    load = commands.add_parser(
        "load",
        help="Replace the current file with a validated CSV",
    )
    load.add_argument("source", help="Path to a CSV file to load")

    # Release 2: pandas analysis commands. They only read the CSV file.
    csv_help = "CSV file to read (default: the --file value)"
    check = commands.add_parser(
        "check",
        help="Check a CSV file and list invalid and duplicate rows",
    )
    check.add_argument("csv", nargs="?", default=None, help=csv_help)

    analyze = commands.add_parser(
        "analyze",
        help="Overview, monthly summary and expense ranking of a CSV file",
    )
    analyze.add_argument("csv", nargs="?", default=None, help=csv_help)

    filt = commands.add_parser(
        "filter",
        help="Show the transactions of one month and/or one category",
    )
    filt.add_argument("csv", nargs="?", default=None, help=csv_help)
    filt.add_argument("--month", default=None, help="Year-month, for example 2026-09")
    filt.add_argument("--category", default=None, help="Category, for example food")

    export = commands.add_parser(
        "export",
        help="Write monthly_summary.csv and category_ranking.csv",
    )
    export.add_argument("csv", nargs="?", default=None, help=csv_help)
    export.add_argument(
        "--out-dir",
        default="exports",
        help="Folder for the exported CSV files (default: exports)",
    )

    return parser


def format_money(amount):
    """Format a number with two decimal places, including a sign."""
    if amount < 0:
        return f"-{abs(amount):.2f}"
    return f"{amount:.2f}"


def print_list(transactions):
    """Print a simple table of transactions to stdout."""
    if not transactions:
        print("No transactions yet.")
        return
    header = f"{'ID':<6} {'Date':<12} {'Kind':<10} {'Category':<15} {'Amount':>10}  {'Currency'}"
    print(header)
    print("-" * len(header))
    for item in transactions:
        print(
            f"{item.id:<6} {item.date:<12} {item.kind:<10} "
            f"{item.category:<15} {item.amount:>10.2f}  {item.currency}"
        )


def print_report(summary):
    """Print totals by kind and by category to stdout."""
    print(f"Transactions: {summary['count']}")
    print()
    print("By kind")
    if not summary["by_kind"]:
        print("  (none)")
    else:
        for kind in ("income", "expense"):
            if kind not in summary["by_kind"]:
                continue
            parts = [
                f"{format_money(amount)} {currency}"
                for currency, amount in sorted(summary["by_kind"][kind].items())
            ]
            print(f"  {kind:<10} {', '.join(parts)}")
    print()
    print("By category")
    if not summary["by_category"]:
        print("  (none)")
    else:
        for category in sorted(summary["by_category"]):
            parts = [
                f"{format_money(amount)} {currency}"
                for currency, amount in sorted(summary["by_category"][category].items())
            ]
            print(f"  {category:<15} {', '.join(parts)}")
    print()
    print("Balance")
    if not summary["balance"]:
        print("  0.00")
    else:
        for currency, amount in sorted(summary["balance"].items()):
            print(f"  {format_money(amount)} {currency}")


def run_pandas_command(args):
    """Run check, analyze, filter or export. Return an exit code.

    Exit codes: 0 = ok, 1 = check found invalid rows, 2 = the file or the
    request cannot be used (message on stderr).
    """
    path = args.csv if args.csv else args.file
    try:
        result = check_file(path)
    except DataFileError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    print(f"File: {path}")
    for line in summarise_quality(result):
        print(line)
    print()

    if args.command == "check":
        return 1 if not result.issues.empty else 0

    clean = result.clean
    if clean.empty:
        print(
            "error: there are no valid transactions, so there is nothing to analyse.",
            file=sys.stderr,
        )
        return 2

    if args.command == "analyze":
        print("Overview (one line per currency)")
        print(table_text(overview(clean)))
        print()
        print("Monthly summary")
        print(table_text(monthly_summary(clean)))
        print()
        print("Expense ranking (highest first)")
        print(table_text(expense_ranking(clean)))
        print(DENOMINATOR_NOTE)
        return 0

    if args.command == "filter":
        if args.month is None and args.category is None:
            print("error: give --month and/or --category.", file=sys.stderr)
            return 2
        try:
            chosen = filter_transactions(clean, args.month, args.category)
        except ValidationError as exc:
            for message in exc.messages:
                print(f"error: {message}", file=sys.stderr)
            return 2
        criteria = []
        if args.month:
            criteria.append(f"month = {args.month}")
        if args.category:
            criteria.append(f"category = {args.category}")
        print("Filter: " + " and ".join(criteria))
        if chosen.empty:
            print("No valid transactions match this filter.")
            return 0
        print(f"{len(chosen)} transaction(s) match")
        print(table_text(chosen[["id", "date", "kind", "category", "amount", "currency"]]))
        print()
        print("Overview of the filtered transactions")
        print(table_text(overview(chosen)))
        print()
        print("Expense ranking of the filtered transactions")
        print(table_text(expense_ranking(chosen)))
        print(DENOMINATOR_NOTE)
        return 0

    if args.command == "export":
        try:
            written = export_reports(clean, args.out_dir, original_file=path)
        except (ValueError, OSError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        for target in written:
            print(f"Wrote {target}")
        return 0

    return 2


MENU = """
What would you like to do?
  1) Add a transaction
  2) List transactions
  3) Show report
  4) Undo last transaction
  5) Load transactions from a CSV file
  6) Quit"""


def ask(prompt, default=None, read=input):
    """Prompt the user for one value. An empty answer returns the default."""
    suffix = f" [{default}]" if default is not None else ""
    answer = read(f"{prompt}{suffix}: ").strip()
    return answer if answer else default


def print_added(item):
    print(
        f"Added {item.id} ({item.date}, {item.kind}, "
        f"{item.category}, {item.amount:.2f} {item.currency})"
    )


def print_undone(item):
    print(
        f"Undone {item.id} ({item.kind}, {item.category}, "
        f"{item.amount:.2f} {item.currency})"
    )


def run_menu(service, read=input):
    """Interactive loop. Prompts only; all rules stay in the service layer.

    An invalid entry prints the validation messages and returns to the
    menu, so nothing invalid is saved and the session keeps going.
    """
    print(f"Personal Budget Manager (file: {service.path})")
    while True:
        print(MENU)
        try:
            choice = ask("Choose 1-6", read=read)
        except EOFError:
            print()
            return 0
        try:
            if choice == "1":
                item = service.add_transaction(
                    amount=ask("Amount (for example 18.50)", read=read),
                    category=ask("Category (for example food)", read=read),
                    kind=ask("Kind (expense or income)", "expense", read=read),
                    date=ask("Date YYYY-MM-DD (blank for today)", read=read),
                    currency=ask("Currency", "EUR", read=read),
                )
                print_added(item)
            elif choice == "2":
                print_list(service.list_transactions())
            elif choice == "3":
                print_report(service.report())
            elif choice == "4":
                print_undone(service.undo_last())
            elif choice == "5":
                source = ask("Path to CSV file", read=read)
                if not source:
                    print("A file path is required.")
                    continue
                loaded = service.replace_with_file(source)
                print(f"Loaded {len(loaded)} transaction(s) from {source}")
            elif choice in ("6", "q", "quit", None):
                print("Goodbye.")
                return 0
            else:
                print("Please enter a number from 1 to 6.")
        except ValidationError as exc:
            for message in exc.messages:
                print(message)
        except OSError as exc:
            print(f"error: {exc}")
        except EOFError:
            print()
            return 0


def main(argv=None):
    """Run one CLI command, or the interactive menu. Return an exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command in (None, "menu"):
        try:
            return run_menu(BudgetService(args.file))
        except ValidationError as exc:
            for message in exc.messages:
                print(message, file=sys.stderr)
            return 2
    if args.command in ("check", "analyze", "filter", "export"):
        return run_pandas_command(args)
    try:
        service = BudgetService(args.file)
        if args.command == "add":
            item = service.add_transaction(
                amount=args.amount,
                category=args.category,
                kind=args.kind,
                date=args.date,
                currency=args.currency,
            )
            print_added(item)
        elif args.command == "list":
            print_list(service.list_transactions())
        elif args.command == "report":
            print_report(service.report())
        elif args.command == "undo":
            print_undone(service.undo_last())
        elif args.command == "load":
            loaded = service.replace_with_file(args.source)
            print(f"Loaded {len(loaded)} transaction(s) from {args.source}")
    except ValidationError as exc:
        for message in exc.messages:
            print(message, file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
