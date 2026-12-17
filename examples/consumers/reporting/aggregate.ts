import { subscribe as listen } from "@archguard/events";

listen("urn:archguard:InvoiceIssued:v1", invoice => {
  console.log(invoice.currency);
});
