"""Pilot invoice service, parsed as source only."""
from archguard.events import publish, subscribe
from pilot.payments.schema import validate
import requests


@subscribe("urn:archguard:PaymentCompleted:v1")
def store(payment):
    currency = payment["currency"]
    validate(currency)
    publish("urn:archguard:InvoiceStored:v1", {"currency": currency})
    requests.get("https://reporting.test/status")
