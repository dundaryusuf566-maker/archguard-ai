"""Accuracy fixture: orders service (Python). Parsed as source only."""
import requests
from archguard.events import publish
from acc.shipping import rates  # ACC[py-import-shipping]

ORDER_PLACED = "urn:acc:OrderPlaced:v1"


def place(order):
    publish("urn:acc:OrderCreated:v1", {"id": order, "rates": rates})  # ACC[py-pub-literal]
    publish(ORDER_PLACED, {"id": order})  # ACC[py-pub-constant]
    requests.get("https://shipping.acc/quote")  # ACC[py-http-literal]


def forward(topic, url, payload):
    publish(topic, payload)  # ACC[py-pub-dynamic]
    requests.post(url, json=payload)  # ACC[py-http-dynamic]


def audit(log):
    log.info("publish('urn:acc:Decoy:v1') https://decoy.acc/x")  # ACC[py-decoy-string]
    # publish("urn:acc:Commented:v1", {})  ACC[py-decoy-comment]


def shadowed():
    def publish(topic, payload):
        return topic, payload
    return publish("urn:acc:Shadowed:v1", {})  # ACC[py-decoy-shadow]


MUTABLE = "urn:acc:Mutable:v1"
MUTABLE = "urn:acc:Changed:v1"


def mutable(payload):
    publish(MUTABLE, payload)  # ACC[py-pub-reassigned]


def imported(payload):
    from acc.topics import SHIPPED  # ACC[py-import-topics]
    publish(SHIPPED, payload)  # ACC[py-pub-imported-constant]
