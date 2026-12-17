"""Sum invoice lines without mixing currencies."""
from reporting.models import Money as Amount


def total(items):
    if not items or len({item.currency for item in items}) != 1:
        raise ValueError("Expected items in one currency")
    return Amount(sum(item.cents for item in items), items[0].currency)
