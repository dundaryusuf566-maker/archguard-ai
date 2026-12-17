from invoice.totals import total


def summary(items):
    amount = total(items)
    return f"{amount.cents} {amount.currency}"
