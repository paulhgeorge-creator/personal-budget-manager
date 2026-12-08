"""Text output and CSV export for the pandas analysis (Release 2)."""

from pathlib import Path

import pandas as pd

from .analysis import expense_ranking, monthly_summary

MONTHLY_FILE = "monthly_summary.csv"
RANKING_FILE = "category_ranking.csv"

DENOMINATOR_NOTE = (
    "Share = category total / total expenses of the same currency "
    "(in the rows analysed) x 100. N/A means that total is zero."
)


def table_text(df, empty_message="(nothing to show)"):
    """Return a DataFrame as an aligned text table with 2 decimals."""
    if df.empty:
        return empty_message
    def two_decimals(value):
        return f"{value:.2f}" if isinstance(value, float) else value

    # Plain float columns and mixed columns (numbers plus the text N/A)
    # both end up with two decimals.
    return df.to_string(
        index=False,
        float_format=lambda value: f"{value:.2f}",
        formatters={
            name: two_decimals for name in df.columns if df[name].dtype == object
        },
    )


def export_reports(clean, out_dir, original_file=None):
    """Write the monthly summary and category ranking as CSV files.

    The files are always named monthly_summary.csv and category_ranking.csv
    inside out_dir. The function refuses to write over the original
    transaction file. Returns the two paths that were written.
    """
    out_dir = Path(out_dir)
    targets = [out_dir / MONTHLY_FILE, out_dir / RANKING_FILE]
    if original_file is not None:
        original = Path(original_file).resolve()
        for target in targets:
            if target.resolve() == original:
                raise ValueError(
                    f"Refusing to overwrite the original transaction file {original}."
                )
    out_dir.mkdir(parents=True, exist_ok=True)
    ranking = expense_ranking(clean)
    # Two decimals everywhere; the share column may hold the text N/A.
    ranking["share_of_expenses_pct"] = ranking["share_of_expenses_pct"].map(
        lambda value: f"{value:.2f}" if isinstance(value, float) else value
    )
    monthly_summary(clean).to_csv(targets[0], index=False, float_format="%.2f")
    ranking.to_csv(targets[1], index=False, float_format="%.2f")
    return targets


def read_back(path):
    """Read an exported CSV back into a DataFrame (text for N/A kept)."""
    return pd.read_csv(path, keep_default_na=False)
