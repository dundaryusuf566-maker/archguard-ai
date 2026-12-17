"""Accuracy fixture: shipping service (Python)."""
from archguard.events import subscribe


@subscribe("urn:acc:OrderCreated:v1")  # ACC[py-sub-decorator]
def on_created(event):
    return event["id"]


subscribe("urn:acc:OrderPlaced:v1", lambda event: event["id"])  # ACC[py-sub-call]
