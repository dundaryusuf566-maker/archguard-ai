"""Billing service: issues an invoice for every placed order."""
from decimal import Decimal

from storefront.bus import subscribe


@subscribe("orders.placed")
def issue_invoice(order):
    amount = Decimal(str(order["totalAmount"]))
    tax = amount * Decimal("0.20")
    return {"order": order["orderId"], "net": amount, "tax": tax, "currency": order["currency"]}
