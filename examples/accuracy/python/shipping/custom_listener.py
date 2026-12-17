"""Company SDKs declared in examples/accuracy/events.json."""
from acme.bus import on
from confluent_kafka import Consumer

consumer = Consumer({"group.id": "shipping"})
consumer.subscribe(["urn:acc:OrderBilled:v1", "urn:acc:OrderPacked:v1"])  # ACC[py-custom-sub-list] ACC[py-custom-sub-list-2]


@on("urn:acc:OrderShipped:v1")  # ACC[py-custom-on]
def shipped(event):
    return event
