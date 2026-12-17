import { subscribe, publish as emit } from "@archguard/events";

subscribe("urn:archguard:PaymentCompleted:v1", payment => {
  const currency = payment.currency;
  emit("urn:archguard:InvoiceIssued:v1", { currency });
});
