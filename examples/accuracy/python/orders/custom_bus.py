"""Company SDKs declared in examples/accuracy/events.json."""
import acme.bus as bus
from acme.bus import emit
from confluent_kafka import Producer

producer = Producer({"bootstrap.servers": "kafka:9092"})


def ship(order):
    emit("urn:acc:OrderShipped:v1", order)  # ACC[py-custom-emit]
    bus.emit(topic="urn:acc:OrderPacked:v1", payload=order)  # ACC[py-custom-module-attr]
    producer.produce("urn:acc:OrderBilled:v1", value=order)  # ACC[py-custom-client]


def resend(topic, order):
    producer.produce(topic, value=order)  # ACC[py-custom-client-dynamic]


def unrelated(order):
    other = object()
    other.produce("urn:acc:NotAClient:v1", order)  # ACC[py-custom-decoy]
