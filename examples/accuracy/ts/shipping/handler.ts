// Accuracy fixture: shipping service (TypeScript).
import { subscribe } from "@archguard/events";

subscribe("urn:acc:OrderCreated:v1", event => event.id); // ACC[ts-sub-literal]
subscribe("urn:acc:OrderPlaced:v1", event => event.id); // ACC[ts-sub-placed]
