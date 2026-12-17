// Company SDKs declared in examples/accuracy/events.json.
import { emit } from "@acme/bus";
import * as kafka from "@acme/kafka";

export function ship(order: string) {
  emit("urn:acc:OrderShipped:v1", { order }); // ACC[ts-custom-emit]
  return kafka.send({ topic: "urn:acc:OrderBilled:v1", messages: [order] }); // ACC[ts-custom-property]
}

export function resend(topic: string, order: string) {
  return kafka.send({ topic, messages: [order] }); // ACC[ts-custom-property-dynamic]
}

export function unrelated(order: string) {
  const local = { send: (message: object) => message };
  return local.send({ topic: "urn:acc:NotAClient:v1", order }); // ACC[ts-custom-decoy]
}
