"""Boundary checks for transactions.

Validation lives in this module only, so the CLI (new entries) and
storage (imported CSV rows) apply the same rules and the same error
messages. Ambiguous values are rejected; they are never silently fixed.
"""

import datetime
import re
from decimal import Decimal, InvalidOperation


# Controlled vocabulary. Unknown categories are rejected, not guessed.
ALLOWED_CATEGORIES = (
    "food",
    "transport",
    "rent",
    "utilities",
    "salary",
    "entertainment",
    "health",
    "education",
    "shopping",
    "other",
)

ALLOWED_KINDS = ("expense", "income")

# T001 style: a capital T followed by at least three digits.
ID_PATTERN = re.compile(r"^T\d{3,}$")

# Exactly three uppercase letters, for example EUR or USD.
CURRENCY_PATTERN = re.compile(r"^[A-Z]{3}$")

# CSV columns, in the order used on disk.
COLUMNS = ("id", "date", "kind", "category", "amount", "currency")


class ValidationError(Exception):
    """Raised when one or more fields fail a boundary check."""

    def __init__(self, messages):
        if isinstance(messages, str):
            messages = [messages]
        self.messages = messages
        super().__init__("\n".join(messages))


def _prefix(row):
    """Return 'Row N: ' when a row number is known, otherwise ''."""
    if row is None:
        return ""
    return f"Row {row}: "


def validate_id(value, row=None):
    """Return a valid id or raise ValidationError."""
    if value is None or str(value).strip() == "":
        raise ValidationError(f"{_prefix(row)}id is required")
    text = str(value).strip()
    if not ID_PATTERN.fullmatch(text):
        raise ValidationError(
            f"{_prefix(row)}id must look like T001 (T followed by at least 3 digits)"
        )
    return text


def validate_date(value, row=None):
    """Return a valid ISO date string (YYYY-MM-DD) or raise ValidationError."""
    if value is None or str(value).strip() == "":
        raise ValidationError(f"{_prefix(row)}date is required")
    text = str(value).strip()
    try:
        datetime.date.fromisoformat(text)
    except ValueError:
        raise ValidationError(
            f"{_prefix(row)}date must be ISO format (YYYY-MM-DD)"
        ) from None
    # Reject values that Python accepts but that are not a plain date,
    # such as a datetime stamp with a time component.
    if text != datetime.date.fromisoformat(text).isoformat():
        raise ValidationError(
            f"{_prefix(row)}date must be ISO format (YYYY-MM-DD)"
        )
    return text


def validate_kind(value, row=None):
    """Return 'expense' or 'income' or raise ValidationError."""
    if value is None or str(value).strip() == "":
        raise ValidationError(f"{_prefix(row)}kind is required")
    text = str(value).strip()
    if text not in ALLOWED_KINDS:
        raise ValidationError(
            f"{_prefix(row)}kind must be expense or income"
        )
    return text


def validate_category(value, row=None):
    """Return a category from the controlled list or raise ValidationError."""
    if value is None or str(value).strip() == "":
        raise ValidationError(f"{_prefix(row)}category is required")
    text = str(value).strip()
    if text not in ALLOWED_CATEGORIES:
        allowed = ", ".join(ALLOWED_CATEGORIES)
        raise ValidationError(
            f"{_prefix(row)}unknown category '{text}'; "
            f"allowed categories are: {allowed}"
        )
    return text


def validate_amount(value, row=None):
    """Return a Decimal amount with at most 2 decimal places, strictly > 0.

    Only ordinary decimal notation is accepted (for example 18.50 or 12).
    Scientific notation, NaN, and Infinity are rejected. Extra decimal
    places are not rounded away on save; they are rejected here instead.
    """
    if value is None or str(value).strip() == "":
        raise ValidationError(f"{_prefix(row)}amount is required")
    text = str(value).strip()
    # Name the precision error before the generic "must be a number" case.
    if re.fullmatch(r"[+-]?[0-9]+\.[0-9]{3,}", text):
        raise ValidationError(
            f"{_prefix(row)}amount must have at most 2 decimal places"
        )
    # An optional sign is allowed so a negative value can still be
    # reported as "amount must be > 0", matching the existing tests.
    if not re.fullmatch(r"[+-]?[0-9]+(\.[0-9]{1,2})?", text):
        raise ValidationError(f"{_prefix(row)}amount must be a number")
    try:
        amount = Decimal(text)
    except InvalidOperation:
        raise ValidationError(
            f"{_prefix(row)}amount must be a number"
        ) from None
    if not amount.is_finite():
        raise ValidationError(f"{_prefix(row)}amount must be a number")
    if amount <= 0:
        raise ValidationError(f"{_prefix(row)}amount must be > 0")
    return amount


def validate_currency(value, row=None):
    """Return a 3-letter ISO currency code or raise ValidationError."""
    if value is None or str(value).strip() == "":
        raise ValidationError(f"{_prefix(row)}currency is required")
    text = str(value).strip()
    if not CURRENCY_PATTERN.fullmatch(text):
        raise ValidationError(
            f"{_prefix(row)}currency must be a 3-letter ISO code (for example EUR)"
        )
    return text


def validate_fields(fields, row=None, require_id=True):
    """Validate a mapping of transaction fields and return clean values.

    `fields` is a dict with keys from COLUMNS. Missing keys or blank
    values produce an error. Values are stripped of surrounding spaces
    but are not otherwise rewritten (no case changes, no defaulting).
    """
    messages = []
    cleaned = {}

    required = COLUMNS if require_id else tuple(name for name in COLUMNS if name != "id")
    validators = {
        "id": validate_id,
        "date": validate_date,
        "kind": validate_kind,
        "category": validate_category,
        "amount": validate_amount,
        "currency": validate_currency,
    }

    for name in required:
        try:
            cleaned[name] = validators[name](fields.get(name), row=row)
        except ValidationError as exc:
            messages.extend(exc.messages)

    if messages:
        raise ValidationError(messages)
    return cleaned
