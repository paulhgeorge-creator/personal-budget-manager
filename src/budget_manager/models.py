"""Transaction schema used by every layer of the budget manager."""


class Transaction:
    """One income or expense record with a fixed set of fields.

    Field contract
    --------------
    id        Unique identifier in T001 format (T followed by digits).
    date      ISO date string, for example 2026-09-04.
    kind      Either "expense" or "income".
    category  A value from the controlled category list.
    amount    A Decimal strictly greater than 0, with at most
              two decimal places. Saved exactly as entered.
    currency  A 3-letter ISO currency code, for example EUR.
    """

    def __init__(self, id, date, kind, category, amount, currency):
        self.id = id
        self.date = date
        self.kind = kind
        self.category = category
        self.amount = amount
        self.currency = currency

    def to_row(self):
        """Return a dict ready to be written as one CSV row."""
        return {
            "id": self.id,
            "date": self.date,
            "kind": self.kind,
            "category": self.category,
            # format(..., "f") keeps the exact decimal places that were
            # entered (18.50 stays 18.50; 12 stays 12).
            "amount": format(self.amount, "f"),
            "currency": self.currency,
        }

    def signed_amount(self):
        """Return amount as negative for expenses and positive for income."""
        if self.kind == "expense":
            return -self.amount
        return self.amount

    def __repr__(self):
        return (
            f"Transaction(id={self.id!r}, date={self.date!r}, "
            f"kind={self.kind!r}, category={self.category!r}, "
            f"amount={self.amount!r}, currency={self.currency!r})"
        )
