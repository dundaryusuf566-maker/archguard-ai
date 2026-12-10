import { subscribe } from "@archguard/events";

subscribe("urn:archguard:PaymentCompleted:v1", payment => {
  console.log(payment.currency);
});
