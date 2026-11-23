"""Command-line interface for the budget manager.

This module only parses arguments and prints results. Budget rules live
in services.py, and file I/O lives in storage.py.

Run from the project folder:

    PYTHONPATH=src python -m budget_manager --help
    PYTHONPATH=src python -m budget_manager add 18.50 --category food
"""

import argparse
import sys

from .services import BudgetService
from .validation import ValidationError


def build_parser():
    """Create the argparse parser with add, list, report, undo, and load."""
    parser = argparse.ArgumentParser(
        prog="python3 -m budget_manager",
        description="Interactive personal budget manager (Release 1)."
    )
    parser.add_argument(
        "--file",
        default="data/transactions.csv",
        help="CSV file used to save and load transactions "
        "(default: data/transactions.csv)",
    )
    commands = parser.add_subparsers(dest="command", required=True)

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


def main(argv=None):
    """Run one CLI command. Return an exit code (0 = success)."""
    parser = build_parser()
    args = parser.parse_args(argv)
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
            print(
                f"Added {item.id} ({item.date}, {item.kind}, "
                f"{item.category}, {item.amount:.2f} {item.currency})"
            )
        elif args.command == "list":
            print_list(service.list_transactions())
        elif args.command == "report":
            print_report(service.report())
        elif args.command == "undo":
            item = service.undo_last()
            print(
                f"Undone {item.id} ({item.kind}, {item.category}, "
                f"{item.amount:.2f} {item.currency})"
            )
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
