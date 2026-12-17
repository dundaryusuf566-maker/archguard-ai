// Accuracy fixture: orders service (TypeScript).
import { publish } from "@archguard/events";
import { rates } from "@acc/shipping"; // ACC[ts-import-shipping]

const ORDER_PLACED = "urn:acc:OrderPlaced:v1";

export function place(order: string) {
  publish("urn:acc:OrderCreated:v1", { id: order, rates }); // ACC[ts-pub-literal]
  publish(ORDER_PLACED, { id: order }); // ACC[ts-pub-constant]
  return fetch("https://shipping.acc/quote"); // ACC[ts-http-literal]
}

export function forward(topic: string, url: string, payload: object) {
  publish(topic, payload); // ACC[ts-pub-dynamic]
  return fetch(url); // ACC[ts-http-dynamic]
}

export function audit() {
  console.log("publish('urn:acc:Decoy:v1') https://decoy.acc/x"); // ACC[ts-decoy-string]
  // publish("urn:acc:Commented:v1", {}); ACC[ts-decoy-comment]
}

export function shadowed() {
  const publish = (topic: string, payload: object) => [topic, payload];
  return publish("urn:acc:Shadowed:v1", {}); // ACC[ts-decoy-shadow]
}

let mutable = "urn:acc:Mutable:v1";

export function changing(payload: object) {
  mutable = "urn:acc:Changed:v1";
  publish(mutable, payload); // ACC[ts-pub-let]
}
