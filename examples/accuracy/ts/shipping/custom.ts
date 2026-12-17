// Company SDKs declared in examples/accuracy/events.json.
import bus from "@acme/bus";
import { subscribe } from "@acme/kafka";

bus.on("urn:acc:OrderShipped:v1", (event: unknown) => event); // ACC[ts-custom-on-default]
subscribe({ topic: "urn:acc:OrderBilled:v1" }); // ACC[ts-custom-subscribe]
