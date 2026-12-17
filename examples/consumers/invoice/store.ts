import { subscribe, publish } from "@archguard/events";

subscribe("urn:archguard:InvoiceIssued:v1", invoice => {
  console.log(invoice.currency);
  publish("urn:archguard:InvoiceStored:v1", { currency: invoice.currency });
});
