"""pandas analysis of the valid transactions (Release 2).

Every function takes the clean DataFrame from data_quality.py (columns
id, date, kind, category, amount, currency, year_month) and returns a
new DataFrame. Nothing here prints or touches files.

Different currencies are never added together. Every total and every
percentage is calculated separately for each currency.
"""

import re

import pandas as pd

from .validation import ValidationError, validate_category

MONTH_PATTERN = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
NOT_AVAILABLE = "N/A"


def overview(df):
    """Count, income, expenses and balance for each currency."""
    columns = ["currency", "transactions", "total_income", "total_expenses", "balance"]
    if df.empty:
        return pd.DataFrame(columns=columns)
    sums = df.pivot_table(
        index="currency", columns="kind", values="amount",
        aggfunc="sum", fill_value=0.0,
    ).reindex(columns=["income", "expense"], fill_value=0.0)
    result = pd.DataFrame({
        "transactions": df.groupby("currency").size(),
        "total_income": sums["income"],
        "total_expenses": sums["expense"],
    })
    result["balance"] = result["total_income"] - result["total_expenses"]
    result = result.round(2).reset_index()
    return result[columns]


def monthly_summary(df):
    """Income, expenses and balance for each currency and year-month."""
    columns = ["currency", "year_month", "total_income", "total_expenses", "balance"]
    if df.empty:
        return pd.DataFrame(columns=columns)
    sums = df.pivot_table(
        index=["currency", "year_month"], columns="kind", values="amount",
        aggfunc="sum", fill_value=0.0,
    ).reindex(columns=["income", "expense"], fill_value=0.0)
    result = pd.DataFrame({
        "total_income": sums["income"],
        "total_expenses": sums["expense"],
    })
    result["balance"] = result["total_income"] - result["total_expenses"]
    result = result.round(2).reset_index()
    return result.sort_values(["currency", "year_month"]).reset_index(drop=True)[columns]


def expense_ranking(df):
    """Total spending by category, highest first, with each share.

    The share (share_of_expenses_pct) is the category total divided by the
    total expenses of the SAME currency in the rows given to this function,
    times 100. If that total is zero the share is the text N/A, and the
    currency appears once with category "(no expenses)" so it is not lost.
    """
    columns = ["currency", "category", "total_expenses", "share_of_expenses_pct"]
    if df.empty:
        return pd.DataFrame(columns=columns)

    expenses = df[df["kind"] == "expense"]
    totals = (
        expenses.groupby(["currency", "category"], as_index=False)["amount"]
        .sum()
        .rename(columns={"amount": "total_expenses"})
    )
    # The denominator: total expenses of the same currency, repeated on each row.
    denominator = totals.groupby("currency")["total_expenses"].transform("sum")
    share = (totals["total_expenses"] / denominator * 100).round(2)
    totals["share_of_expenses_pct"] = share.astype(object)
    totals["total_expenses"] = totals["total_expenses"].round(2)

    # Currencies that have transactions but zero expenses: show N/A, not 0/0.
    spent_currencies = set(totals["currency"])
    placeholders = [
        {"currency": cur, "category": "(no expenses)",
         "total_expenses": 0.0, "share_of_expenses_pct": NOT_AVAILABLE}
        for cur in sorted(set(df["currency"]) - spent_currencies)
    ]
    if placeholders:
        totals = pd.concat([totals, pd.DataFrame(placeholders)], ignore_index=True)

    totals = totals.sort_values(
        ["currency", "total_expenses", "category"],
        ascending=[True, False, True],
    ).reset_index(drop=True)
    return totals[columns]


def filter_transactions(df, year_month=None, category=None):
    """Select rows by year-month (YYYY-MM) and/or category.

    Both filters are optional. When both are given, a row must match both.
    Raises ValidationError for a badly formed month or an unknown category,
    so a typo is reported instead of silently returning nothing.
    """
    if year_month is not None:
        if not MONTH_PATTERN.fullmatch(year_month.strip()):
            raise ValidationError(
                f"month must look like 2026-09 (YYYY-MM), got '{year_month}'"
            )
    if category is not None:
        category = validate_category(category)

    mask = pd.Series(True, index=df.index)
    if year_month is not None:
        mask &= df["year_month"] == year_month.strip()
    if category is not None:
        mask &= df["category"] == category
    return df[mask].sort_values(["date", "id"]).reset_index(drop=True)
